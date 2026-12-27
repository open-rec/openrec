"""Select a shared set of physical cores for the two local Standalone JVMs."""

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
    cpus = selected[:CORES]
    if cpus[-1] - cpus[0] == CORES - 1:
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


if __name__ == "__main__":
    print(local_cpus())
