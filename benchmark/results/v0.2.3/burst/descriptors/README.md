# Cluster bursts and Linux file descriptors

**The default 20-thread run passed the [full audit](#rebuilt-image).**
The 32-thread run still had a New node timeout. Neither run had invalid
warmup replies. Client tail latency remains sensitive to the network path.

On this host, a burst that filled the process's descriptor table could delay
both new sockets and file opens by hundreds of milliseconds. We reproduced
the delay without Java, then moved the first table allocation to the container
launcher. The changes leave request and node timeouts, the model, the worker
count and the admission ramp unchanged.

## What stopped the graph

In run `base8`, the second wave of 100 clients started at 03:17:20.424 UTC
on 2026-12-28. The following sequence combines Linux samples and JVM logs.

| UTC | Observation |
|---|---|
| 03:17:20.447 | A Reactor thread was in uninterruptible sleep in `accept4`. |
| 03:17:20.451 | All 256 descriptor slots were occupied. |
| 03:17:20.457 | The JVM's VM thread was in uninterruptible sleep in `openat`. |
| 03:17:20.870 | A G1 safepoint ended after 418.58 ms. The JVM took 0.081 ms to reach it. |
| 03:17:20.872 | The descriptor table now had 512 slots. |
| 03:17:20.877 | Both threads had left uninterruptible sleep. |
| 03:17:20.901 | The first affected graph trace was logged. Eight graphs had 30 node timeouts in total. |

The VM thread used 0.419 ms of CPU during the sampled 420 ms wait. Its
recorded run-queue delay did not increase. The container reported no CFS
throttling. In `normal4`, another 256-to-512 transition coincided with a
380 ms VM thread wait and 16 node timeouts in eight graphs.
All those requests returned 12 ranked items, so checking only HTTP status
or list size would have missed the failures.

The [previous 420 ms event](../README.md#cpu-placement-controls) spent almost
all of its time **reaching** a safepoint. The two new events spent most of
their time **at** the safepoint. Earlier runs have no descriptor samples.
We cannot attribute every earlier HTTP 500 or node timeout to this mechanism.

[Thread samples](waits.csv) include `accept4` (288) and `openat` (257) in
the two relevant thread types after the first wave started. We sampled
`/proc/<pid>/task/<tid>/{stat,schedstat,syscall}` approximately every 10 ms.
Times bound the observed state changes. They are not exact syscall durations.
We sampled `FDSize` and open descriptors approximately every 5 ms from
`/proc/<pid>/status` and `/proc/<pid>/fd`. The [timeout traces](timeouts.csv)
show queue, execution and graph durations. The first three runs lacked syscall
sampling and the first four lacked descriptor sampling.

## Controlled tests

### Growing the table in isolation

Each round used three fresh Python processes. The second thread, when present,
waited on an event. We timed `dup2` on a single open `/dev/null` descriptor,
closing each duplicate immediately afterwards. The target numbers alternated
between the last available slot and the next one. The prepared case temporarily
used descriptor 1,023 before starting the second thread.

| Process | Targets 64, 128, 256, 512 | Median | Maximum | Above 50 ms |
|---|---:|---:|---:|---:|
| Single thread | 80 | 1.260 µs | 3.499 µs | 0 |
| Two threads | 80 | 14.026 ms | 353.966 ms | 6 |
| Two threads, table prepared | 80 | 0.370 µs | 1.142 µs | 0 |

In the same two-thread process, the adjacent targets 63, 127, 255 and 511
took at most 1.839 µs. [All measurements](dup2.csv) include the table sizes
before and after each operation. To repeat the check, run the following on
a Linux host with a soft file limit of at least 1,024. Each invocation needs
a fresh process with a small initial descriptor table.

```bash
for mode in single multi pre; do
  python3 - "$mode" <<'PY'
import os
import sys
import threading
import time
from pathlib import Path

def slots():
    return int(Path("/proc/self/status").read_text().split("FDSize:")[1].splitlines()[0])

fd = os.open("/dev/null", os.O_RDONLY)
mode = sys.argv[1]
if mode == "pre":
    os.dup2(fd, 1023)
    os.close(1023)
stop = threading.Event()
worker = threading.Thread(target=stop.wait)
if mode != "single":
    worker.start()
try:
    for target in (63, 64, 127, 128, 255, 256, 511, 512):
        before = slots()
        start = time.monotonic_ns()
        os.dup2(fd, target)
        elapsed = time.monotonic_ns() - start
        os.close(target)
        print(mode, target, before, slots(), elapsed)
finally:
    stop.set()
    if mode != "single":
        worker.join()
    os.close(fd)
PY
done
```

### Alternating cold starts

Each fresh rec-server received eight waves of 100 new connections with
300 ms between waves. The [cold-start table](cold.csv) separates the eight
exploratory runs (`base`) from four alternating pairs (`pre` then `normal`).
The two arms used the same JARs, a 20-thread executor and the same running
dependencies. Each pair started with the prepared table. The client used
the Docker published port for every run.

| Launcher | Complete replies | Runs with node timeouts | Node timeouts | Longest traffic safepoint | Worst wave P99 |
|---|---:|---:|---:|---:|---:|
| Original | 3,200 / 3,200 | 1 / 4 | 16 | 378.594 ms | 1,025.777 ms |
| Prepared table | 3,200 / 3,200 | 0 / 4 | 0 | 7.575 ms | 2,208.047 ms |

The change removed in-service table growth in this range. Four pairs cannot
establish a failure probability. Client latency still varied substantially.

### The published port can add a separate delay

In `pre4` the first 84 graph executions finished within 650 ms. The number of
open descriptors returned to its idle value of 157. About 2.09 seconds after
the wave started, the last 16 requests began entering the graph. No comparable
safepoint occurred in rec-server.

We replaced the service with a one-byte echo server with a prepared descriptor
table. Each of 12 trials used 100 synchronized connections over a fresh Docker
published port followed by 100 direct connections to the same container. Clients
held each connection open for 350 ms after receiving the byte. Times exclude
that hold. We alternated the client process's table preparation between trials.

* All 12 published ports grew the `docker-proxy` table from 512 to 1,024 slots.
  Three trials took over 300 ms. The slowest client waited 1,201.573 ms.
* Direct connections took at most 5.375 ms across the 12 trials.
* [Proxy observations](forwarding.csv) include the interval from first sampled
  uninterruptible sleep to table growth. In trial 11 it was 1,201.127 ms.

This reproduces a source of delay outside the JVM. We did not sample the proxy
during `pre4`, so the cause of that individual outlier remains uncertain.
The order of the two routes was fixed. Keep the route constant for comparisons
and inspect the published port separately when diagnosing first traffic.

## Rebuilt image

The rebuilt image ran the following fixed sweeps on fresh JVMs. Keep the
20-thread default. Both configurations need repeated runs to assess reliability.

| Workers | Warmup invalid at 128, previous → current | Complete attempts | Graph events | Peak open descriptors | Longest safepoint | Strict check |
|---|---:|---:|---:|---:|---:|---|
| 20 | 16 → 0 | 58,900 / 58,900 | 0 | 427 | 20.034 ms | Pass |
| 32 | 8 → 0 | 58,900 / 58,900 | 1 | 439 | 25.456 ms | Fail |

Each JVM retained 1,024 descriptor slots. Neither container recorded CFS
throttling. Each run includes a fresh process, 200 warmup and 2,000 measured
requests with eight clients, then 100 warmup and 8,000 measured requests
at each of seven levels. No requests were retried. The
[previous 16-core runs](../README.md#fixed-sweep-on-16-shared-cores) used a
different start time and dependency state. These differences do not establish
a throughput improvement.

| Clients | 20 threads valid QPS | P99 (ms) | 32 threads valid QPS | P99 (ms) |
|---:|---:|---:|---:|---:|
| 8 | 186.90 | 59.34 | 185.81 | 60.04 |
| 16 | 264.67 | 98.95 | 263.20 | 92.43 |
| 24 | 276.56 | 138.28 | 280.59 | 144.22 |
| 32 | 278.52 | 180.43 | 289.80 | 183.53 |
| 64 | 279.12 | 328.94 | 288.81 | 336.16 |
| 128 | 271.78 | 745.93 | 291.54 | 562.38 |
| 256 | 276.81 | 1,042.19 | 289.64 | 1,631.69 |

- 20 threads · [preconditioning](fixed20-pre.json) · [fixed sweep](fixed20-sweep.json)
- 32 threads · [preconditioning](fixed32-pre.json) · [fixed sweep](fixed32-sweep.json)

At 128 clients, the 20-thread P99 rose from 650.14 to 745.93 ms. At 256 clients
the 32-thread P99 rose from 1,083.26 to 1,631.69 ms. In that 32-thread sample,
all 98 requests exceeding 1.5 seconds overlapped a [proxy transition](proxy32.csv)
from 1,024 to 2,048 slots. A proxy thread first appeared in uninterruptible
sleep at 03:28:19.016 UTC. The larger table appeared at 03:28:19.957 UTC.
This is an association. The 941 ms interval remains part of the client figures.

On separate restarts, each configuration passed eight cold waves and 40
additional waves of 100 fresh connections. All 9,600 results had 12 ranked
items and all graph counters were clean. The peak per-wave P99 was 743.282 ms
cold and 664.302 ms afterwards with 20 workers, and 802.252 ms cold and
576.634 ms afterwards with 32 workers. The second phase used a 250 ms gap
and request offset 40,500. The cold rows appear as `cold20` and `cold32`
in [cold.csv](cold.csv).

### Short transitions on the same image

Four additional 32-worker restarts used the same image. We launched Java
directly, ran the prepared launcher twice, then launched Java directly again.
Each restart used the 2,200-request preconditioning pass followed by 100
warmup and 600 measured requests at each of 64 and 128 clients. All four
[short runs](transitions.csv) passed, including the direct Java controls.
The launcher prevented table growth. The short runs did not reproduce the
earlier response failures and cannot quantify how much the error rate changed.
They do not replace the full sweeps.

### Remaining New timeout

At 64 clients, request `benchmark-39462` recorded 0 ms queued and 104 ms
executing New against a 100 ms budget. The graph took 214 ms. The
[nearby traces](new-window.csv) show that New usually completed much faster.
The server's table did not grow, and no logged rec-server safepoint overlapped
the estimated node interval of 03:27:46.625–03:27:46.729 UTC. The Elasticsearch
safepoint ending at 03:27:46.690 lasted 2.38 ms.

[Per-thread samples](faults.csv) recorded 47,072 minor faults, zero major
faults and 105 observations of uninterruptible sleep across 45 threads in
that interval. Similar spikes also occurred without timeouts. We cannot tell
from these counters which part of the two sequential New searches took the
time. The [New node follow-up](../new-node/README.md) times both searches,
connection acquisition and response handling on fresh JVMs.

A later 32-worker burst run recorded 63,192 process minor faults
and 63,119 host NUMA hint faults in about 110 ms following a 65,536-page
increase in the host NUMA PTE update counter. That burst completed with
clean graph counters. The NUMA counts cover the whole host. They were
not collected during the New timeout, so they cannot establish causation.

## Test scope

These are local diagnostics on Linux 5.10.134-18.al8.x86_64, OpenJDK
Temurin 21.0.11 and a shared Xeon Platinum 8469C host. The isolated Docker
network ran rec-server, Redis, Elasticsearch and one CPU rank-engine worker
using the fixture and the LR models. The live New index was initialized
and empty. The serving containers shared CPUs 32–47. The driver used 88–91.
The JVM used a 1–3 GiB heap, G1 with a 40 ms pause target, safepoint logging
and a 30 ms diagnostic safepoint timeout. The latter emits warnings only.
No host kernel settings or container privileges changed.

The isolated driver checked rec-server readiness and rank-engine health
directly in place of the console preflight. Ranking, HTTP traffic, Prometheus
scrapes, the fixture order and the strict CSV audit used the distribution
benchmark code. The sweeps used the published loopback port. The echo
experiment alone used a direct bridge route for comparison. No continuous
writes, offline training, streaming, Airflow or browser workload ran against
this stack. The shell launcher affects both container profiles and local-source
deployments. It skips preallocation below a soft limit of 1,024. Larger tables,
other launchers and other hosts need their own measurements.
