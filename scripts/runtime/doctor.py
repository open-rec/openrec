"""Read-only startup checks. Only the launcher's explicit --fetch step can pull images."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
DEPLOY = ROOT / "deploy"


def output(*args):
    proc = subprocess.run(args, capture_output=True, text=True, timeout=45)
    if proc.returncode:
        raise ValueError(proc.stderr.strip() or f"{args[0]} failed")
    return proc.stdout.strip()


def configurations(mode, gpu):
    files = ["-f", DEPLOY / mode / "docker-compose.yml"]
    if gpu:
        files += ["-f", DEPLOY / mode / "gpu.yml"]
    apps = ["docker", "compose", *files]
    if mode == "cluster" and os.getenv("OPENREC_HA") == "true":
        apps = [sys.executable, DEPLOY / mode / "ha/compose.py"]
    return [
        json.loads(output(DEPLOY / "platform/platform.sh", mode, "config", mode, "--format", "json")),
        json.loads(output(*apps, "config", "--format", "json")),
    ]


def collect(configs):
    ports = {12345: "Web Demo"}
    images = set()
    names = {}
    for config in configs:
        for name, service in config["services"].items():
            if service.get("image"):
                images.add(service["image"])
            if "container_name" in service:
                names[service["container_name"]] = config["name"]
            for binding in service.get("ports", []):
                if binding.get("protocol") != "tcp" or not binding.get("published"):
                    continue
                port = int(binding["published"])
                if port in ports:
                    raise ValueError(f"port {port} is configured for both {name} and {ports[port]}")
                ports[port] = name
    return ports, images, names


def occupied(port):
    # A wildcard bind also detects listeners on interfaces other than localhost.
    with socket.socket() as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("", port))
        except OSError:
            return True
    return False


def check_ports(configs, mode, ports, names):
    errors = []
    containers = output("docker", "ps", "-a", "--format",
                        '{{.Names}}|{{.Label "com.docker.compose.project"}}|'
                        '{{.Label "com.docker.compose.service"}}|{{.State}}|{{.Ports}}')
    owners = {}
    for line in containers.splitlines():
        name, project, service, state, mappings = line.split("|", 4)
        if name in names and project != names[name]:
            errors.append(f"container name {name} already belongs to {project or 'another deployment'}")
        if state == "running":
            for port in re.findall(r":(\d+)->\d+/tcp", mappings):
                owners[int(port)] = (project, service, name)
    for port, service in sorted(ports.items()):
        project, existing, name = owners.get(port, ("", "", ""))
        if project == configs[0]["name"] and existing == service:
            continue  # Shared infrastructure can be reused.
        if mode == "standalone" and project == "openrec-cluster-apps":
            continue  # Standalone explicitly stops the cluster applications.
        if mode == "standalone" and port == 12345 and cluster_web_active():
            continue
        if name or occupied(port):
            owner = f" by {name}" if name else ""
            hint = (f"run deploy/stop.sh {project.split('-')[1]} first"
                    if project in ("openrec-standalone-apps", "openrec-cluster-apps")
                    else f"check ss -lntp 'sport = :{port}'")
            errors.append(f"{service} port {port} is occupied{owner}, {hint}")
    return errors


def cluster_web_active():
    state = DEPLOY / "cluster/.runtime"
    try:
        if (state / "web.cid").is_file():
            cid = (state / "web.cid").read_text().strip()
            return bool(re.fullmatch("[a-f0-9]{64}", cid)) and output(
                "docker", "inspect", "-f", '{{.State.Running}}|{{index .Config.Labels "openrec.web"}}',
                cid) == f"true|{state}"
        pid = int((state / "web.pid").read_text())
        return str(state / "build/openrec/web/target/") in Path(f"/proc/{pid}/cmdline").read_text()
    except (OSError, ValueError):
        return False


def resources(mode, info):
    cpu, ram, disk = (4, 8, 15) if mode == "standalone" else (12, 32, 60)
    available = (info["NCPU"], info["MemTotal"] // 2**30, shutil.disk_usage(ROOT).free // 2**30)
    print("Docker: %d CPUs, %d GiB RAM. Workspace: %d GiB free." % available)
    if any(a < b for a, b in zip(available, (cpu, ram, disk))):
        print(f"warning: allow approximately {cpu} CPUs, {ram} GiB memory and {disk} GiB free "
              "for this demo. Check the Docker data disk separately.", file=sys.stderr)


def workspace_images(configs, images, jre_image):
    # One-shot services can reuse an image built by a different service.
    local = {s["image"] for cfg in configs for s in cfg["services"].values()
             if s.get("image") and "build" in s}
    external = (images | {jre_image}) - local
    orphaned = sorted(ref for ref in external if ref.startswith("localhost/open-rec/openrec/"))
    if orphaned:
        raise ValueError(f"workspace image missing its build definition: {', '.join(orphaned)}")
    return local, external


def missing_images(images):
    cached = output("docker", "image", "ls", "--format", "{{.Repository}}:{{.Tag}}")
    return sorted(images.difference(cached.splitlines()))


def verify_bundle():
    bundle = DEPLOY / "bundle"
    if (bundle / "VERSION").read_bytes() != (ROOT / "VERSION").read_bytes():
        raise ValueError("workspace/jar versions differ, unpack a clean copy")
    subprocess.run(["sha256sum", "--check", "--quiet", "SHA256SUMS"], cwd=bundle, check=True)
    subprocess.run([ROOT / "init/tools/ensure-model-artifacts.sh", "--check-only"], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("standalone", "cluster"))
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    mode = args.mode
    bundle = os.getenv("OPENREC_BUNDLE") == "true"
    gpu = os.getenv("OPENREC_GPU") == "true"
    errors = []
    if sys.version_info < (3, 10):
        print("error: install Python 3.10+ and put python3 on PATH", file=sys.stderr)
        return 1
    try:
        manifest = json.loads((ROOT / "release/openrec.json").read_text())
    except (OSError, ValueError) as exc:
        print(f"error: cannot read workspace manifest: {exc}", file=sys.stderr)
        return 1
    for name, component in manifest["components"].items():
        if mode not in component["required_for"]:
            continue
        path = ROOT.parent / name
        if not path.is_dir():
            errors.append(f"missing {path}, extract the full workspace or run scripts/release/checkout-components.sh")
    state = DEPLOY / mode / ".runtime"
    writable = state if state.exists() else state.parent
    if not writable.is_dir() or not os.access(writable, os.W_OK):
        errors.append(f"{writable} must be a writable directory")
    if bundle and not args.fetch:
        try:
            verify_bundle()
        except (OSError, ValueError, subprocess.CalledProcessError) as exc:
            errors.append(f"bundle verification failed ({exc}), extract a clean workspace")
    try:
        version = output("docker", "compose", "version", "--short")
        if tuple(map(int, re.findall(r"\d+", version)[:2])) < (2, 20):
            errors.append(f"Docker Compose 2.20+ required, found {version}")
        info = json.loads(output("docker", "info", "--format", "{{json .}}"))
        if info.get("OSType") != "linux" or not sys.platform.startswith("linux"):
            errors.append("use a local Linux Docker engine with host networking")
        if bundle and info.get("Architecture") not in ("amd64", "x86_64"):
            errors.append("the packaged workspace requires linux/amd64")
        if gpu and "nvidia" not in info.get("Runtimes", {}):
            errors.append("NVIDIA container runtime missing, omit --gpu for CPU ranking")
        configs = configurations(mode, gpu)
        ports, images, names = collect(configs)
        if bundle:
            local, images = workspace_images(configs, images, os.environ["OPENREC_JRE_IMAGE"])
        if not args.fetch:
            resources(mode, info)
            errors.extend(check_ports(configs, mode, ports, names))
            count = sum(len(c["services"]) for c in configs)
            print(f"{mode}: {count} Compose services, {len(ports)} published ports including Web Demo.")
            if bundle:
                count = len(missing_images(images))
                print(f"Startup will build {len(local)} images from workspace sources using the Docker cache.")
                print(f"Third-party runtime images: {len(images) - count} cached, {count} to download.")
        elif not bundle:
            errors.append("--fetch requires a packaged workspace")
        elif not errors:
            missing = missing_images(images)
            for i, image in enumerate(missing, 1):
                print(f"Pulling image {i}/{len(missing)}: {image}", flush=True)
                if subprocess.run(["docker", "pull", image]).returncode:
                    errors.append(f"cannot pull {image}, check registry access and retry the same command")
                    break
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        errors.append(f"check Docker, Compose and the workspace: {exc}")
    for error in errors:
        print("error:", error, file=sys.stderr)
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
