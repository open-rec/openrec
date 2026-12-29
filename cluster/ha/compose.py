"""Generate an optional two-replica application stack from the resolved cluster contract."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent


def replicate(project):
    services = project["services"]
    upstream = "openrec-gateway"
    services["rec-algorithm-runner"]["environment"]["REC_CONSOLE_URL"] = f"http://{upstream}:8095"
    services["rec-console"]["environment"].update(
        REC_SERVER_URL=f"http://{upstream}:13579",
        RANK_ENGINE_URL=f"http://{upstream}:8123",
        OPENREC_FACT_REPLICAS="http://rec-server:13579,http://rec-server-peer:13579")
    server = services["rec-server"]["environment"]
    if not server["OPENREC_RUNTIME_JDBC"].startswith("jdbc:postgresql:") or not (
        services["rec-console"]["environment"]["OPENREC_METADATA_URL"].startswith(("postgresql:", "postgres:"))
    ):
        raise ValueError("replicated applications require PostgreSQL")
    if float(services["rank-engine"]["environment"]["MODEL_SYNC_SECONDS"]) <= 0:
        raise ValueError("replicated ranking requires model synchronization")
    config = json.loads(server["SPRING_APPLICATION_JSON"])
    config["rank"]["host"] = server["RANK_HOST"] = upstream
    config["rank"]["port"] = server["RANK_PORT"] = "8123"
    server["SPRING_APPLICATION_JSON"] = json.dumps(config)
    ports = []
    for name in ("rec-server", "rank-engine", "rec-console"):
        original = services[name]
        ports.extend(original.pop("ports"))
        peer = services[name + "-peer"] = deepcopy(original)
        peer.pop("build", None)
        peer["pull_policy"] = "never"
        peer["hostname"] = peer["container_name"] = name + "-peer"
        if name == "rec-server":
            for mount in peer["volumes"]:
                if mount["target"] == "/var/lib/rec-server":
                    mount["source"] = "rec-server-peer-data"
                    break
            else:
                raise ValueError("each outbox must have its own volume")
    project["volumes"]["rec-server-peer-data"] = {}
    services[upstream] = {
        "image": "haproxy:3.0-alpine", "restart": "unless-stopped",
        "networks": {"openrec-bigdata": None}, "ports": ports,
        "volumes": [{"type": "bind", "source": str(HERE / "haproxy.cfg"),
                     "target": "/usr/local/etc/haproxy/haproxy.cfg", "read_only": True}],
    }
    return project


def main():
    args = sys.argv[1:]
    compose = ["docker", "compose", "-f", str(HERE.parent / "docker-compose.yml")]
    if args[:1] == ["-f"]:
        compose.extend(args[:2])
        args = args[2:]
    resolved = subprocess.check_output([*compose, "config", "--format", "json"])
    # Keep credentials off disk. Compose config already escaped dollars for re-import.
    payload = json.dumps(replicate(json.loads(resolved)))
    subprocess.run(["docker", "compose", "-f", "-", *args], input=payload, text=True, check=True)


if __name__ == "__main__":
    main()
