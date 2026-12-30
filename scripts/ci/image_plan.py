"""Generate Bake targets from the same resolved Compose services as the launchers."""
import argparse
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]
GROUPS = {
    "standalone": ("redis", "elasticsearch", "rec-server", "rec-console"),
    "stream": ("zookeeper-1", "kafka-1", "flink-jobmanager"),
    "storage": ("namenode", "hive-metastore", "hbase-master"),
    "training": ("spark-master", "rec-algorithm-runner"),
    "cpu": ("rank-engine",),
    "gpu": ("rank-engine",),
}


def services(path):
    config = subprocess.check_output(["docker", "compose", "-f", path, "--profile", "*",
                                      "config", "--format", "json"], text=True)
    return json.loads(config)["services"]


def plan(group, catalog, cache=False):
    targets = {}
    for name in GROUPS[group]:
        service = catalog[name]
        build = service["build"]
        target = {
            "context": build["context"],
            "dockerfile": build.get("dockerfile", "Dockerfile"),
            "tags": [service["image"]],
            "args": dict(build.get("args", {})),
            "contexts": dict(build.get("additional_contexts", {})),
        }
        if name == "rec-algorithm-runner":
            # A containerized builder cannot see the runner's local Docker images.
            target["args"]["SPARK_IMAGE"] = "openrec-spark-base"
            target["contexts"]["openrec-spark-base"] = "target:spark-master"
        if cache:
            backend = f"type=gha,version=2,scope=openrec-{group}-{name}-amd64"
            target["cache-from"] = [backend]
            target["cache-to"] = [backend + ",mode=min,ignore-error=true"]
        targets[name] = target
    return {"group": {"default": {"targets": list(targets)}}, "target": targets}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("group", choices=GROUPS)
    parser.add_argument("--cache", action="store_true")
    parser.add_argument("--names", action="store_true")
    args = parser.parse_args()
    catalog = services(ROOT.parent / "bigdata-platform/docker-compose.yml")
    catalog.update(services(ROOT / "deploy/cluster/docker-compose.yml"))
    payload = plan(args.group, catalog, args.cache)
    if args.names:
        for target in payload["target"].values():
            print(target["tags"][0])
    else:
        print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
