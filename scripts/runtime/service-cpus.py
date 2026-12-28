"""Select physical cores for local serving containers on a large NUMA host."""

import argparse
import os
from pathlib import Path
import subprocess
import sys


CORES = 24


def cpu_ids(spec):
    for part in spec.strip().split(","):
        first, _, last = part.partition("-")
        yield from range(int(first), int(last or first) + 1)


def choose_cpus(system, allowed):
    """Use one hardware thread per core only on large, multi-node hosts."""
    nodes = []
    for path in sorted((system / "node").glob("node[0-9]*/cpulist")):
        cores = {}
        for cpu in cpu_ids(path.read_text()):
            if cpu in allowed:
                siblings = system / f"cpu/cpu{cpu}/topology/thread_siblings_list"
                cores.setdefault(siblings.read_text().strip(), cpu)
        if cores:
            nodes.append(sorted(cores.values()))
    if len(nodes) < 2 or sum(map(len, nodes)) < 2 * CORES:
        return ""
    selected = max(nodes, key=len)
    if len(selected) < CORES:
        return ""
    return format_cpus(selected[:CORES])


def format_cpus(cpus):
    if cpus[-1] - cpus[0] == len(cpus) - 1:
        return f"{cpus[0]}-{cpus[-1]}"
    return ",".join(map(str, cpus))


def local_cpus(system=Path("/sys/devices/system")):
    # Host CPU numbers need not match those in a remote daemon or a Desktop VM.
    if (sys.platform != "linux" or os.environ.get("DOCKER_HOST")
            or os.environ.get("DOCKER_CONTEXT", "default") != "default"):
        return ""
    try:
        allowed = os.sched_getaffinity(0)
        if len(allowed) < 2 * CORES:
            return ""
        host = os.uname()
        info = subprocess.check_output(
            ["docker", "info", "--format", "{{.Name}} {{.KernelVersion}} {{.NCPU}} {{.CPUSet}}"],
            text=True, stderr=subprocess.DEVNULL, timeout=5,
        ).strip()
        if info != f"{host.nodename} {host.release} {os.cpu_count()} true":
            return ""
        return choose_cpus(system, allowed)
    except (OSError, ValueError, subprocess.SubprocessError):
        # Missing topology data must not prevent startup.
        return ""


def cluster_sets(layout, selected):
    """Return CPU lists in rec-server, rank-engine, ES and Redis order."""
    if not selected:
        return ()
    if layout == "shared":
        return (selected,) * 4
    cpus = list(cpu_ids(selected))
    if layout != "split" or len(cpus) != CORES:
        raise ValueError("split placement requires 24 physical cores")
    return tuple(format_cpus(part) for part in (
        cpus[:8], cpus[8:12], cpus[12:22], cpus[22:],
    ))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cluster", choices=("shared", "split"))
    args = parser.parse_args()
    selected = local_cpus()
    if args.cluster:
        print(" ".join(cluster_sets(args.cluster, selected)))
    else:
        print(selected)
