# Cluster burst validation for v0.2.3

The [stability retest](stability/README.md) covers the latest candidate.
The earlier runs here document how the failures were reproduced.

The [descriptor investigation and retest](descriptors/README.md) follows
these runs. The five sweeps below used the earlier container launcher.
The [New node investigation](new-node/README.md) examines the remaining
recall timeouts on the revised launcher.

**One of five fixed sweeps passed every check.** The five runs covered
294,500 attempts. Only the 32-worker run on CPUs 48–71 passed.
The [placement controls](#cpu-placement-controls)
show the warmup and timed failures separately.

## Fixed sweep on 16 shared cores

The [previous candidate](../README.md#cluster-follow-up) returned 40 and 65
HTTP 500 responses in 100 warmup attempts at 128 clients, with 20 and 32
blocking threads respectively. That historical run counted graph outcomes
only during timed traffic. This follow-up measures both phases.

**The strict checks still fail on 16 shared cores.** At 128 clients, 16 of the
100 warmup calls failed with 20 threads and 8 failed with 32. Every other
level warmup passed. The 20-thread sweep returned all 56,000 timed lists
with complete rank scores and clean graph counters. The 32-thread sweep
had seven timed HTTP 500s (one at 64 clients and six at 128), plus three
New timeouts at 32 clients that still returned complete ranked lists.
Both preconditioning passes were clean. No failed request was discarded.

| Clients | 20 threads valid QPS | P99 (ms) | 32 threads valid QPS | P99 (ms) |
|---:|---:|---:|---:|---:|
| 8 | 184.09 | 60.63 | 184.23 | 60.07 |
| 16 | 256.30 | 99.08 | 256.39 | 101.36 |
| 24 | 267.94 | 154.56 | 275.29 | 144.29 |
| 32 | 267.99 | 193.42 | 281.19 | 199.61 |
| 64 | 266.43 | 334.97 | 279.89 | 340.74 |
| 128 | 265.39 | 650.14 | 279.56 | 587.94 |
| 256 | 266.00 | 1,142.30 | 282.01 | 1,083.26 |

Each sweep uses a fresh rec-server process and the same running dependencies.
With 8 clients we first send 200 warmup and 2,000 timed requests. Each of the
seven levels then uses 100 warmup and 8,000 timed requests. Only the latter
8,000 per level contribute to the table. Each client reuses its connection within
a level. The empty live New index was prepared with the data-processor
startup code. With 20 threads, valid throughput was almost flat from 24
through 256 clients. The P99 at 256 clients reached 1,142.30 ms.

- 20 threads · [preconditioning](cluster-20-preheat.json) · [sweep](cluster-20-fixed.json)
- 32 threads · [preconditioning](cluster-32-preheat.json) · [sweep](cluster-32-fixed.json)

## Why restart protection alone missed the issue

An intermediate build warmed the graph and raised its admission limit once
after startup. It passed the [20-thread sweep](cluster-20-fixed-startup.json)
but the [32-thread sweep](cluster-32-fixed-startup.json) still had **60 HTTP
500s among 100 warmup requests at 128 clients**. All 8,000 timed requests at
that level succeeded. The separate preconditioning passes were clean at
[20](cluster-20-preheat-startup.json) and [32](cluster-32-preheat-startup.json)
threads. The strict audit rejected the 32-thread run.

At the transition the client had about 70 ms without requests in flight,
then launched the next 100 in about 17 ms. [Traces](startup-32-timeouts.csv) show 37 Filter, 35 Trigger,
23 Combine and 10 Black timeouts across 60 requests. These nodes all use Redis.
The JVM logged no long pause explaining that window. We kept the original
driver schedule and limited the number of simultaneous graphs again when
traffic drains. The following wave tables use **before** for the prior candidate, **startup**
for that one-time ramp and **after** for the revised burst handling.

All eight failed 32-thread warmup calls overlapped a 420.28 ms rec-server
safepoint ending at 02:44:05.163 UTC. Reaching it took 417.78 ms. In the
20-thread run the first failures preceded a 222.92 ms safepoint. Short
garbage collection times alone do not rule out scheduling delays.

## CPU placement controls

The audit includes all 58,900 attempts per row. Warmup counts cover 700 attempts
across seven levels and the subset of 100 at 128 clients. Incomplete lists include all
invalid replies and short lists among the 56,000 timed requests. A graph event can fail the audit even when all
three counts are zero.

| Serving CPUs | Threads | Warmup invalid, all | Warmup invalid at 128 | Timed incomplete | QPS at 128 | P99 at 128 (ms) | Audit | Data |
|---|---:|---:|---:|---:|---:|---:|---|---|
| 32–47 | 20 | 16 | 16 | 0 | 265.39 | 650.14 | Fail | [pre](cluster-20-preheat.json) · [sweep](cluster-20-fixed.json) |
| 32–47 | 32 | 8 | 8 | 7 | 279.56 | 587.94 | Fail | [pre](cluster-32-preheat.json) · [sweep](cluster-32-fixed.json) |
| 24–47 | 20 | 14 | 0 | 0 | 312.20 | 716.42 | Fail | [pre](placement-same-20-preheat.json) · [sweep](placement-same-20-fixed.json) |
| 48–71 | 20 | 0 | 0 | 5 | 331.09 | 545.24 | Fail | [pre](placement-20-preheat.json) · [sweep](placement-20-fixed.json) |
| 48–71 | 32 | 0 | 0 | 0 | 353.14 | 542.90 | Pass | [pre](placement-32-preheat.json) · [sweep](placement-32-fixed.json) |

For CPUs 24–47 we extended the original mask by eight physical cores on
the same NUMA node. The volumes, client placement, JVM options, model and
20-worker configuration stayed the same. The run came later with warm
dependencies. CPUs 48–71 used a second isolated stack with fresh volumes
on the other NUMA node, driver CPUs 80–83 and extra JVM safepoint timeout
logging. Some windows overlapped on disjoint CPU sets. All settings use
one hardware thread per physical core. CPU affinity does not reserve cores
or bind memory.

The 24-core, 32-worker case passed the full audit once. With 20 workers
the wider mask on the original node still saw 14 warmup failures at
64 clients. The second node saw five timed Combine timeouts at eight
clients with 20 workers. Wider placement alone cannot guarantee stability.
Keep the current defaults,
size the serving set for the actual host and repeat the strict checks
before raising concurrency. The [Cluster placement guide](../../../../deploy/cluster/README.md#optional-cpu-placement)
covers shared and split CPU sets. The presets affect four online services.
These test stacks restricted the supporting containers too.

## First traffic after readiness

This separate test starts 100 clients together, each opening a fresh connection.
Eight waves run with 300 ms of idle time between them. There is no
preconditioning between readiness and the first wave. The table reports the
highest P99 of the individual waves. Graph events include node failures,
timeouts, cancellations and request deadline overruns. One failed request
can contribute multiple events.

| Live index | Threads | Build | Complete | HTTP 500 | Missing rank | Graph events | Highest wave P99 (ms) |
|---|---:|---|---:|---:|---:|---:|---:|
| absent | 20 | [before](absent-20-before.json) | 760 / 800 | 39 | 1 | 292 | 2,823.90 |
| absent | 20 | [startup](absent-20-startup.json) | 785 / 800 | 15 | 0 | 68 | 889.43 |
| absent | 20 | [after](absent-20-after.json) | 800 / 800 | 0 | 0 | 0 | 941.31 |
| absent | 32 | [before](absent-32-before.json) | 743 / 800 | 53 | 4 | 532 | 854.51 |
| absent | 32 | [startup](absent-32-startup.json) | 800 / 800 | 0 | 0 | 0 | 827.70 |
| absent | 32 | [after](absent-32-after.json) | 800 / 800 | 0 | 0 | 0 | 874.16 |
| initialized | 20 | [before](initialized-20-before.json) | 751 / 800 | 49 | 0 | 344 | 3,253.98 |
| initialized | 20 | [startup](initialized-20-startup.json) | 799 / 800 | 1 | 0 | 5 | 907.16 |
| initialized | 20 | [after](initialized-20-after.json) | 784 / 800 | 16 | 0 | 104 | 839.00 |
| initialized | 32 | [startup](initialized-32-startup.json) | 800 / 800 | 0 | 0 | 0 | 846.00 |
| initialized | 32 | [after](initialized-32-after.json) | 784 / 800 | 15 | 1 | 104 | 1,573.04 |

With the initialized live index and 20 threads, incomplete responses fell
from 49 to 16 in these two cold samples. The revised 32-thread run had 15
HTTP 500s and one missing rank. All 8,000 later requests across those two
runs returned 12 valid ranked items, with clean graph counters. The separate
absent-index checks passed on the revised build. The short cold runs vary
considerably. They do not establish an effect size for the code change.

In the intermediate build with the live index absent, 15 requests failed in wave three at 20
threads. The [node timings](absent-20-timeouts.csv) show 13 Combine timeouts
with execution times of 225–255 ms against a 150 ms budget. Two more requests
timed out in filtering, blacklist or trigger reads. The JVM reported an
`ICBufferFull` safepoint at 02:28:20.456 UTC lasting 113.05 ms, including
112.86 ms reaching the safepoint. The first failed trace was logged at
02:28:20.330. This overlap does not establish a single cause. Creating an
index changes the ES request path, and neither index state isolates host
contention or JIT effects.

## Repeated bursts after the first eight waves

Each sequence below uses 40 additional waves with 250 ms of idle time and starts at request
offset 40,500, matching the first user position of the 128-client level.

| Live index | Threads | Build | Complete | HTTP 500 | Missing rank | Graph events | Highest wave P99 (ms) |
|---|---:|---|---:|---:|---:|---:|---:|
| absent | 20 | [before](absent-20-before.json) | 4,000 / 4,000 | 0 | 0 | 0 | 546.45 |
| absent | 20 | [startup](absent-20-startup.json) | 4,000 / 4,000 | 0 | 0 | 0 | 488.13 |
| absent | 32 | [before](absent-32-before.json) | 3,996 / 4,000 | 0 | 4 | 9 | 529.06 |
| absent | 32 | [startup](absent-32-startup.json) | 4,000 / 4,000 | 0 | 0 | 0 | 537.42 |
| initialized | 20 | [startup](initialized-20-startup.json) | 4,000 / 4,000 | 0 | 0 | 0 | 492.72 |
| initialized | 20 | [after](initialized-20-after.json) | 4,000 / 4,000 | 0 | 0 | 0 | 656.63 |
| initialized | 32 | [startup](initialized-32-startup.json) | 4,000 / 4,000 | 0 | 0 | 2 | 550.42 |
| initialized | 32 | [after](initialized-32-after.json) | 4,000 / 4,000 | 0 | 0 | 0 | 629.79 |

On the initialized 16-core stack, the worst wave P99 rose from 492.72
to 656.63 ms at 20 threads and from 550.42 to 629.79 ms at 32 threads
relative to the startup-only ramp. Fewer graphs start together, and clients
can spend longer waiting. Include that time in the latency budget.

A [separate restart on CPUs 48–71 with 20 threads](placement-cold.json)
produced 800 of 800 complete lists and 31 graph events in the cold phase,
then 4,000 of 4,000 complete lists and 0 graph events in the steady phase.

## What changed

- Cluster warms 256 complete graph executions at up to 8 concurrent probes,
  then requires three consecutive normal-budget rounds. A failed scoring call
  now fails the probe when ranking is enabled. Live traffic retains its fallback.
- The item graph runs two constant-time feature preparation steps on the
  graph caller. In earlier traces the user ID copy sometimes consumed its entire
  20 ms budget in the queue. Inline work still checks the deadline on publication.
- Blocking API workers initially allow eight recommendations across both
  routes. Every 32 calls that return normally add a slot up to the worker limit.
  Once the last active and waiting calls finish, the next burst starts at eight.
  `/ready` shows the current admission limit. Waiting adds client latency.
  The request and node timeouts, model, candidate sizes and ranking policy
  are unchanged. No benchmark request is retried.
- The item and user startup samples reached readiness together. Both routes
  returned 12 ranked results and the Redis ZADD count stayed unchanged through
  the probes and smoke requests. Pointing rec-server at a closed rank port with
  a four-attempt limit left readiness in FAILED with zero admitted requests.
  Both `/ready` and the item API returned 503 while `/health` succeeded.

## Reproduce and interpret

Follow [the burst protocol](../../../README.md#burst-validation) and
[readiness guide](../../../../docs/recommendation-readiness.md). Use a separate
rec-server restart for the fixed sweep. Before that sweep run the 8-client
preconditioning pass described above. Keep each output directory for
`python3 -m benchmark.reporting.check_sweep`. The burst JSON groups the original driver outputs
by phase. `launch_ms` measures the spread of client request starts.

The final absent-index check uses a separate alias prefix over the same ten
snapshot indices, with no live index under that prefix. This preserves the
initialized index. Earlier absent-index runs predate index creation.

These are local runs on 2026-12-28 UTC with synthetic fixture data and a
single CPU ranking worker. For the main runs, serving containers shared
CPUs 32–47 on a
Xeon Platinum 8469C host. The main client ran on 88–91. The Java 21 process used
a 1–3 GiB heap, a 40 ms G1 pause target and safepoint logging. The earlier
32-thread control also enabled virtual-thread pinning diagnostics. All
builds carry candidate
version 0.2.3. We retained the same bootstrap data and restarted rec-server
between builds in the main environment.
This exercise excludes continuous ingestion, streaming and training. Each setting
has one sweep or wave sequence. Shared-host noise, cache state and run order
limit causal and statistical conclusions.
