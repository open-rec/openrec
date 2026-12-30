#!/usr/bin/env python3
"""Prepare local release summaries or verify the public OpenRec organization before publication."""

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[2]
DIST = "https://github.com/open-rec/openrec"
BEGIN, END = "<!-- openrec:release -->", "<!-- /openrec:release -->"
PAGES = {
    ("openrec", "README.md"): "en",
    (".github", "profile/README.md"): "en",
    (".github", "profile/README.zh-CN.md"): "zh-CN",
}
LOCK = "openrec_experiments/compatibility.json"


def release_block(version, highlights, language):
    tag = "v" + version
    # A release page must give the command that actually exists in the pinned tag.
    start_command = "./standalone/start.sh" if version == "0.2.6" else "./deploy/start.sh standalone"
    label = "验证记录" if language == "zh-CN" else "Validation"
    if tuple(map(int, version.split("."))) >= (0, 2, 8):
        commands = f"""name=openrec-workspace-{version}
base={DIST}/releases/download/{tag}
curl -fLO "$base/$name.tar.gz" &&
  curl -fLO "$base/$name.sha256" &&
  sha256sum --check "$name.sha256" &&
  tar -xzf "$name.tar.gz" &&
  cd "$name" &&
  ./start.sh standalone"""
    else:
        commands = f"""git clone --branch {tag} --depth 1 {DIST}.git openrec-workspace/openrec
cd openrec-workspace/openrec
./scripts/release/checkout-components.sh
{start_command}"""
    return f"""{BEGIN}
```bash
{commands}
```

**[{tag}]({DIST}/releases/tag/{tag})** · [{label}]({DIST}/blob/{tag}/release/VALIDATION.md)

{highlights[language]}
{END}"""


def update_page(text, block):
    if text.count(BEGIN) != 1 or text.count(END) != 1 or text.index(BEGIN) > text.index(END):
        raise ValueError("expected one ordered pair of OpenRec release markers")
    prefix, suffix = text.split(BEGIN)[0], text.split(END)[1]
    if "git clone --branch" in prefix + suffix:
        raise ValueError("duplicate checkout command outside release markers")
    return prefix + block + suffix


def expected_lock(root, manifest, commit):
    catalog = (root / "model/feature/catalog/feature.catalog.json").read_bytes()
    return {
        "version": manifest["version"],
        "distribution_commit": commit,
        "algorithm_commit": manifest["components"]["rec-algorithm"]["ref"],
        "bootstrap_artifacts": manifest["contracts"]["bootstrap_artifacts"],
        "catalog_version": json.loads(catalog)["catalog_version"],
        "catalog_sha256": hashlib.sha256(catalog).hexdigest(),
    }


def api(path):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "openrec-release"}
    if os.getenv("GITHUB_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
    request = Request("https://api.github.com/" + path, headers=headers)
    for attempt in range(3):
        try:
            with urlopen(request, timeout=25) as response:
                return json.load(response)
        except (URLError, TimeoutError) as exc:
            if attempt == 2 or (isinstance(exc, HTTPError) and exc.code < 500):
                raise ValueError(f"GitHub GET {path} failed ({exc})") from exc
            time.sleep(2 ** attempt)


def public_repositories():
    branches = {}
    page = 1
    while True:
        rows = api(f"orgs/open-rec/repos?type=public&per_page=100&page={page}")
        for row in rows:
            if not row["archived"]:
                branches[row["name"]] = row["default_branch"]
        if len(rows) < 100:
            return branches
        page += 1


def public_file(name, branch, path):
    result = api(f"repos/open-rec/{name}/contents/{path}?" + urlencode({"ref": branch}))
    return base64.b64decode(result["content"], validate=False).decode("utf-8")


def check_distribution(root, manifest, version):
    errors = []
    if manifest["version"] != version or manifest["status"] != "released":
        errors.append("release/openrec.json must describe the released VERSION")
    for path in ("RELEASE_NOTES.md", "release/VALIDATION.md", "release/COMPONENTS.md", "CHANGELOG.md"):
        text = (root / path).read_text(encoding="utf-8")
        heading = next((x for x in text.splitlines() if x.startswith("## " if path == "CHANGELOG.md" else "# ")), "")
        if not re.search(r"\bv?" + re.escape(version) + r"(?=\s|$)", heading):
            errors.append(f"{path} has no current release heading for v{version}")
    components = (root / "release/COMPONENTS.md").read_text(encoding="utf-8")
    for name, spec in manifest["components"].items():
        if f"https://github.com/open-rec/{name}/tree/{spec['ref']})" not in components:
            errors.append(f"release/COMPONENTS.md needs the pinned {name} revision")
    return errors


def check_project_links(projects, read):
    """Check each companion's navigation at the revision being audited."""
    errors = []
    paths = {name: ["RELEASE_NOTES.md", "CHANGELOG.md"] for name in projects}
    paths["experiments"] = [LOCK]
    paths[".github"] = ["profile/README.md", "profile/README.zh-CN.md"]
    for name, targets in sorted(paths.items()):
        text = read(name, "README.md")
        for target in [DIST + "#quick-start", *targets]:
            if f"]({target})" not in text:
                errors.append(f"{name}/README.md missing link to {target}")
    return errors


def sync_architecture(profile, standalone, cluster):
    """Keep the deployment charts in the organization guide aligned with the distribution."""
    chart = re.compile(r"`{3}mermaid\nflowchart .*?\n`{3}", re.DOTALL)
    small, large = chart.findall(standalone), chart.findall(cluster)
    if len(small) != 1 or len(large) != 2 or len(chart.findall(profile)) != 3:
        raise ValueError("expected Standalone, Cluster and replicated Cluster diagrams")
    diagrams = iter(small + large)
    return chart.sub(lambda match: next(diagrams), profile)


def release_sources(version, commit, pins, defaults):
    """Read the exact published candidates before merging them to default branches."""
    if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
        raise ValueError("release branches require a stable version")
    branch = f"release/{version}"

    def head(name):
        ref = api(f"repos/open-rec/{name}/git/ref/heads/{branch}")
        return ref["object"]["sha"]

    sources = {name: head(name) for name in ("openrec", "experiments", ".github")}
    if sources["openrec"] != commit:
        raise ValueError(f"openrec/{branch} differs from the tagged distribution")
    for name, pin in pins.items():
        if not re.fullmatch(r"[0-9a-f]{40}", pin):
            if pin != f"v{version}":
                raise ValueError(f"unexpected component ref for {name}")
            pin = api(f"repos/open-rec/{name}/commits/{pin}")["sha"]
        component_version = public_file(name, pin, "VERSION").strip()
        if component_version == version:
            if head(name) != pin:
                raise ValueError(f"{name}/{branch} differs from the pinned revision")
        else:
            # Reused, independently versioned components need no new release branch.
            base = quote(defaults[name], safe="")
            comparison = api(f"repos/open-rec/{name}/compare/{pin}...{base}?per_page=1")
            if comparison["status"] not in ("identical", "ahead"):
                raise ValueError(f"{name}/{base} does not contain {pin}")
        sources[name] = pin
    return sources


def audit(root, mode):
    version = (root / "VERSION").read_text().strip()
    manifest = json.loads((root / "release/openrec.json").read_text())
    if manifest["version"] != version:
        raise ValueError("release/openrec.json differs from VERSION")
    if mode == "distribution" and manifest.get("status") != "released" and version.endswith("-dev"):
        return []
    highlights = json.loads((root / "release/highlights.json").read_text())
    if highlights["version"] != version or not all(highlights[k].strip() for k in ("en", "zh-CN")):
        raise ValueError("update both release/highlights.json summaries and their version")
    errors = [] if mode == "write" else check_distribution(root, manifest, version)
    pins = {name: spec["ref"] for name, spec in manifest["components"].items()}
    expected = set(pins) | {"openrec", ".github", "experiments"}
    remote = mode in ("remote", "remote-release")
    branches = public_repositories() if remote else {}
    if remote and set(branches) != expected:
        raise ValueError(f"review active public repositories, missing {sorted(expected - set(branches))}, "
                         f"unclassified {sorted(set(branches) - expected)}")

    if mode not in ("distribution", "write"):
        commit = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
    if mode == "remote-release":
        branches = release_sources(version, commit, pins, branches)

    def local_path(name, path):
        return (root if name == "openrec" else root.parent / name) / path

    def read(name, path):
        if remote:
            return public_file(name, branches[name], path)
        return local_path(name, path).read_text(encoding="utf-8")

    changes = {}
    for (name, path), language in PAGES.items():
        if mode == "distribution" and name != "openrec":
            continue
        current = read(name, path)
        try:
            updated = update_page(current, release_block(version, highlights, language))
        except ValueError as exc:
            errors.append(f"{name}/{path}: {exc}")
            continue
        if name == ".github":
            if re.search(r"github\.com/open-rec/(model|auto-test)(?:[/?#)]|$)", current):
                errors.append(f"{name}/{path} links to an archived component")
            linked = set(re.findall(r"https://github\.com/open-rec/([\w.-]+)", current))
            missing = expected - {".github"} - linked
            if missing:
                errors.append(f"{name}/{path} missing links to {sorted(missing)}")
        if updated != current:
            if mode == "write":
                changes[local_path(name, path)] = updated
            else:
                errors.append(f"{name}/{path} is out of sync with v{version}")
    if mode != "distribution":
        path = "profile/architecture.md"
        profile = read(".github", path)
        try:
            updated = sync_architecture(profile, read("openrec", "deploy/standalone/README.md"),
                                        read("openrec", "deploy/cluster/README.md"))
            if updated != profile:
                if mode == "write":
                    changes[local_path(".github", path)] = updated
                else:
                    errors.append(f".github/{path} deployment diagrams are out of sync")
        except ValueError as exc:
            errors.append(f".github/{path}: {exc}")
    if mode == "write" and not errors:
        for path, content in changes.items():
            path.write_text(content, encoding="utf-8")
            print("updated", path)
    if mode in ("write", "distribution"):
        return errors

    errors.extend(check_project_links(pins, read))
    lock = json.loads(read("experiments", LOCK))
    wanted = expected_lock(root, manifest, commit)
    if lock != wanted:
        changed = sorted(k for k in set(lock) | set(wanted) if lock.get(k) != wanted.get(k))
        errors.append(f"experiments/{LOCK} differs from tagged distribution: {changed}")

    if mode == "remote-release":
        return errors  # release_sources already checked the candidate revisions.

    # Independent component versions may lag the distribution. Check ancestry, not equal version numbers.
    for name, ref in sorted(dict(pins, openrec=commit).items()):
        if remote:
            branch = quote(branches[name], safe="")
            comparison = api(f"repos/open-rec/{name}/compare/{ref}...{branch}?per_page=1")
            present = comparison["status"] in ("identical", "ahead")
        else:
            present = subprocess.run(["git", "-C", str(local_path(name, ".")), "merge-base",
                                      "--is-ancestor", ref, "HEAD"]).returncode == 0
        if not present:
            errors.append(f"{name}/{branches.get(name, 'HEAD')} does not contain {ref}")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--write", dest="mode", action="store_const", const="write",
                       help="refresh local release summaries and the organization diagrams")
    group.add_argument("--distribution", dest="mode", action="store_const", const="distribution",
                       help="check the distribution checkout without sibling repositories")
    group.add_argument("--remote-release", dest="mode", action="store_const", const="remote-release",
                       help="verify public release branches and immutable component refs before publishing")
    group.add_argument("--remote", dest="mode", action="store_const", const="remote",
                       help="verify public default branches on GitHub instead of the local workspace")
    mode = parser.parse_args().mode or "local"
    try:
        errors = audit(ROOT, mode)
    except (KeyError, ValueError, OSError, subprocess.CalledProcessError) as exc:
        errors = [str(exc)]
    for error in errors:
        print("error:", error, file=sys.stderr)
    if errors:
        return 1
    print(f"OpenRec release documentation ({mode}) OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
