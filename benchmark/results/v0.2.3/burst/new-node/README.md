# Cluster New timeouts and JSON provider discovery

The [stability retest](../stability/README.md) follows this investigation
with the packaged provider, Redis batch decoding changes and cold restarts.

**Repeated JSON provider discovery is a measurable source of contention.**
On 16 shared cores at 64 clients, reusing the provider inside the ES client
cut New P99 by 31.1%, reduced client P99 by 6.8% and increased valid QPS by
6.7%. Each figure compares the arithmetic means of two runs per setting.
For P99 we averaged the two run percentiles. The experiment affected every
ES branch. Its throughput gain cannot be attributed to New alone.

We retained the Cluster Compose default of 20 API workers and the ES pool of 24
during this investigation. The 32-worker diagnostic used temporary
instrumentation. We did not change the DAG, ranking, deadlines, launcher
or shipping dependencies in this experiment.

Across [29 restarts](audit.csv), 22 passed the strict audit. All 298,700
attempts are included. Warmup returned complete lists with clean graph
counters in every run. The seven failed runs used 32 workers. Five failed
on a New timeout despite a complete ranked response. One delayed profiling
run had 33 HTTP 500s, and a separate extracted-JAR control had four.
All six runs using 20 workers passed. The configurations and probes differed
across groups, so the overall pass fraction is descriptive only.


## Reversing the change

| Run | Provider | New lock waits ≥10 ms | Prepare P99 (ms) | Decode P99 (ms) | New P99 (ms) | Client P99 (ms) | Valid QPS | Graph events |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| j1 | Discover | 972 | 24.85 | 29.34 | 54.64 | 347.15 | 275.77 | 1 |
| k1 | Reuse | 0 | 1.99 | 1.15 | 38.13 | 320.92 | 295.29 | 0 |
| k2 | Reuse | 0 | 1.80 | 1.07 | 38.07 | 328.16 | 292.86 | 0 |
| j2 | Discover | 1,011 | 26.16 | 29.91 | 56.01 | 349.58 | 275.49 | 0 |

After restoring discovery, long monitor waits returned and throughput fell
back to its initial level. Both reuse runs passed. The last original run
also passed. The data support a latency improvement. Two pairs cannot
establish that the optimization prevents all timeouts.

[Lookup counts](lookup.csv) cover 8,000 measured requests per restart.
Each complete pair usually called the provider four times, twice per
search. Each reuse run served all 32,000 calls from the warmed reference.
Across all ES searches the [monitor count](monitors.csv) fell from 4,734
and 4,672 to zero at the 10 ms threshold. Shorter waits were outside the
recording configuration. [CPU usage](cpu.csv) across the four services
remained near 14.5 cores, with less CPU time in rec-server and more in ES.

### Why provider lookup matters

This build pairs elasticsearch-java 8.5.0 with jakarta.json-api 2.0.1.
We inspected the shipped bytecode. `JsonpUtils.provider()` delegates to
`JsonProvider.provider()`, which starts provider discovery with
`ServiceLoader.load`. The JFR stacks show the Spring Boot nested JAR
loader opening and reading service resources during this path. New uses
both the request builder and the typed ES response parser twice.

Probe 4 adds a counter and an optional shortcut inside the ES client's
`JsonpUtils.provider()`. The original path discovers a provider normally.
The experimental path returns a previously discovered provider from
the same JVM. Both paths used the same agent, JARs, 32 API workers,
24 ES connections, dynamic heap and a JFR recording restricted to Java
monitor contention of at least 10 ms, enabled at JVM startup. Each JVM
started fresh. We ran the original, reuse twice, then the original again.

The agent is a diagnostic tool. Its process-wide reference assumes one
provider and class loader. Adopting such a reference could change provider
selection or lifetime in other environments. It is absent from every
distributed artifact. A production change should use a supported library
or packaging option and verify compatibility in both serving modes.

In j1, request 1648 spent 70.39 ms in snapshot decoding. Its live search
started but did not yield a response. The method finished after 105.85 ms.
The graph recorded a timeout and the client received all 12 ranked items.
We retain the node duration, attempted calls and observed lookups.
Missing timings are recorded as `-1` in [events.csv](events.csv).
[Stage counts](stages.csv) exclude missing measurements and incomplete
decode pairs. The monitor samples do not carry request IDs, so we cannot
attribute an individual wait to this request.

## Does extracting the JAR suffice?

We extracted the same Spring Boot 4.1.1 archive with its built-in
`-Djarmode=tools` extract command. We mounted the small application JAR
and its adjacent dependency directory and used the same launcher.
Discovery remained enabled. The instrumented 32-worker run (l1) passed at
282.45 QPS with a 51.32 ms New P99. It still recorded 883 New monitor waits
of at least 10 ms, all in provider discovery. Spring Boot loader frames
disappeared but 881 stack traces now included the JDK's `ZipFile`.

This isolates a cost of repeated service discovery across two packaging
layouts. Extracting the JAR alone leaves substantial contention. The
[controls without the agent](controls.csv) also exercise each layout at
20 and 32 workers. They report graph mean execution times. They have no
per-request probe from which to calculate New P99.

The extracted 32-worker control without any agent (`flat32`) had four
HTTP 500 responses in 8,000 measured requests. [Traces 463–466](filter.csv)
show New completed on all four. Filter timed out on all four and Trigger
timed out on two. In request 466 the graph recorded 48 ms queued and 2 ms
executing Filter against its 50 ms budget. The other three recorded zero
whole milliseconds queued. A 3.62 ms safepoint overlapped those requests.
The available data cannot distinguish Redis latency from blocking and
scheduling delays. These failures need separate investigation.

## The first 18 restarts

The initial 18 restarts covered 185,400 requests. All returned 12 ranked
items, including the three that timed out in New. All preconditioning and
warmup graph counters were clean. Every timeout was in a measured window
at 64 clients with 32 API workers and 24 ES connections. The graph
reported 0 ms queued for each.

| Run / request | New elapsed (ms) | Snapshot (ms) | Live (ms) | Combined connection time (ms) | Combined ES took (ms) | Combined time after headers (ms) |
|---|---:|---:|---:|---:|---:|---:|
| a1 / 986 | 125.64 | 50.44 | 75.12 | 3.06 | 3 | 61.23 |
| a2 / 5409 | 100.06 | 52.99 | 47.00 | 2.74 | 3 | 82.54 |
| e2 / 1576 | 101.64 | 90.41 | 11.15 | 3.25 | 0 | 75.79 |

[Per-request events](events.csv) include GC overlap and process page faults.
The search totals already include connection time and the time after headers.
New also builds queries and merges results outside the two calls. ES reports
integer milliseconds. A reported zero can include sub-millisecond work.
The [timing boundaries](#timing-boundaries) explain why method and graph
durations can differ.

## What changing the ES pool did

The first four restarts alternated between the original pool and a larger
one in the order A, B, B, A. We then repeated with the Compose worker
default. Each pair below lists the two observations in chronological order.

| Workers / connections | Runs | Valid QPS | Client P99 (ms) | New P99 (ms) | Connection P99 (ms) | New timeouts |
|---|---|---:|---:|---:|---:|---:|
| 32 / 24 | a1, a2 | 275.69 / 274.48 | 340.20 / 354.83 | 53.73 / 53.08 | 19.76 / 18.86 | 1 / 1 |
| 32 / 48 | b1, b2 | 272.78 / 266.33 | 348.09 / 358.93 | 51.91 / 50.02 | 1.64 / 2.31 | 0 / 0 |
| 20 / 24 | c1, c2 | 267.06 / 264.41 | 333.79 / 341.54 | 28.30 / 29.11 | 4.40 / 4.45 | 0 / 0 |

Doubling the pool reduced time spent acquiring connections. The two runs
with the larger pool had slightly lower throughput and higher client P99
than both original runs. A larger pool alone has little support here.

## Heap and NUMA controls

In a1 and a2, G1 increased the committed heap by 82 and 78 MiB during the
slow call. The JVM recorded 21,139 and 19,749 minor faults over the next
five sample intervals, roughly 50 ms. The corresponding safepoints
lasted 9.90 and 8.98 ms. The pauses explain only part of the delay.

In e2 the JVM was restricted to NUMA node 0 for memory allocation.
A New timeout still occurred. The next heap increase ended 3.15 seconds
after New started. The snapshot search took 90.41 ms, including 63.16 ms
between REST return and typed search return. The live search took 11.15 ms.
There were only 610 process minor faults around the entire call.
We did not measure thread CPU time in that run.

[Heap changes](growth.csv) list committed size changes at logged GC
completions. [Window counts](windows.csv) classify New calls by start
time in the 60 ms leading up to the next GC completion. The labels
`growth` and `ordinary` distinguish a larger heap from all other collections.
The remaining starts are in `other`. We chose 60 ms after inspecting the
first two events. These exploratory windows include calls that finished
before the pause, and the smallest groups have very few observations.

All eight runs below used probe 2, 32 workers and 24 connections. The first
four varied the allowed memory nodes for rec-server only. The next four
fixed the heap at 1 GiB with and without `-XX:+AlwaysPreTouch`. The sequence
was D, E, E, D, F, G, G, F.

| Setting | Runs | New P99 (ms) | New max (ms) | GC pauses | New timeouts |
|---|---|---:|---:|---:|---:|
| 1–3 GiB, nodes 0–1 | d1, d2 | 52.15 / 52.47 | 93.93 / 82.25 | 164 / 163 | 0 / 0 |
| 1–3 GiB, node 0 | e1, e2 | 52.21 / 55.45 | 98.14 / 101.64 | 162 / 166 | 0 / 1 |
| 1 GiB, nodes 0–1 | f1, f2 | 53.01 / 53.42 | 84.64 / 86.69 | 180 / 180 | 0 / 0 |
| 1 GiB, nodes 0–1, pre-touch | g1, g2 | 51.54 / 50.96 | 86.70 / 82.49 | 179 / 180 | 0 / 0 |

The fixed heap prevented growth and increased collection frequency.
Pre-touch gave a small reduction in New P99 here. The dynamic controls d1
and d2 also passed. These pairs do not justify a fixed heap for deployments
with different memory limits or working sets.

## What the workers were waiting for

For four more restarts we switched only the blocking API pool size in the
order 32, 20, 20, 32. The graph still ran New on virtual threads. To measure
CPU time, probe 3 sampled the Linux carrier thread on both sides of each
`decode` interval. We required matching native thread IDs within each of
the two intervals. All 32,000 measured requests matched.

| Workers | Runs | New P99 (ms) | Decode P99 (ms) | Carrier CPU P99 (ms) | Run queue P99 (ms) |
|---|---|---:|---:|---:|---:|
| 32 | h1, h2 | 53.86 / 51.71 | 27.86 / 25.82 | 0.72 / 0.70 | 7.22 / 6.90 |
| 20 | i1, i2 | 28.67 / 29.02 | 13.26 / 13.13 | 0.73 / 0.76 | 4.45 / 4.96 |

In h1, among the slowest 80 combined decode intervals, median wall time
was 35.00 ms, median carrier CPU time was 0.54 ms and median runnable wait
was 1.36 ms. The corresponding h2 medians were 30.17, 0.53 and 0.75 ms.
The [scheduler data](scheduler.csv) support looking for blocking inside
response handling. These percentiles describe different distributions.
Subtracting them would give an invalid estimate of lock time.

The CPU measure uses `CLOCK_THREAD_CPUTIME_ID` and runnable wait uses
`/proc/thread-self/schedstat`. Carrier reuse and remounting can occur between
samples. The reads straddle the timed boundaries, so the wait counter
occasionally exceeded the wall interval. We kept those samples and counted
them in `sched_gt_wall`. The [CPU samples](cpu.csv) use 100 ms intervals
and report mean CPU cores from container CPU time. In h1 and h2 the four
containers together used about 14.5 of 16 cores. Elasticsearch used about
7.9 and rec-server 5.7. No rec-server CFS throttling was recorded.

## The profiler changed the workload

A separate run (`prof`) started a 28-second JFR profile 20 seconds into
the JVM lifetime. It had [33 HTTP 500 responses in this run](failures.csv).

* The request at eight clients spanned a 63.57 ms `RedefineClasses`
  safepoint as the delayed recording began.
* All 32 failed requests at 64 clients overlapped the same 999.04 ms
  safepoint. The JVM spent 994.38 ms reaching it and 4.49 ms at it. The
  30 ms warning named only `JFR Periodic Tasks`. We cannot tell what
  delayed that thread for the entire interval. These requests exceeded
  their graph deadlines.

[Control runs](controls.csv) retain these failures separately. Four of the
five New timeouts in this 64-client phase coincided with the long stall. The
fifth, request 2178, logged 12 ms queued and 87 ms executing later in the
run and returned 12 items. We count all five separately from the timed
probes. The 227 graph events include node outcomes and graph deadline
overruns. Several belong to the same request.

Within the recorded part of measured traffic, 3,082 of 3,125 Java monitor
entries lasting at least 10 ms had both `EsService.search` and
`jakarta.json.spi.JsonProvider.provider` on the stack. All 561 New events
included the provider. Of these, 328 occurred during response decoding
and 233 when building requests with `withJson`. Spring Boot loader frames
were present in 556. A single request can acquire many monitors. The
[monitor counts](monitors.csv) include overlapping waits across threads.

A separate JVM recorded only allocation samples starting before readiness.
The [allocation-only run](allocation-only.csv) had 8,492 weighted samples
during measured traffic. Its 10,300 responses were complete, with one
101 ms New timeout at 64 clients. The longest safepoint in that phase
was 23.75 ms. Request 3634's 177 ms graph ended between two GC pauses.
This run had no per-search instrumentation.

The two allocation recordings attributed 16.0% and 16.2% of sampled weight
to stacks containing JSON provider discovery. In both recordings, Combine
accounted for the largest share by graph node (32.7% and 30.6%), with
Redis bulk item reads contributing to that work. New itself accounted for
6.3% and 6.2%. Provider discovery affects multiple branches.
The [delayed profile](allocation-prof.csv) covered only part of measured
traffic and included the long stall. Each dimension in the allocation
tables groups the same samples independently and lists up to 15 entries.
These are estimates of allocation volume. They do not measure retained heap.

## Test design

These measurements on 2026-12-28 follow the
[Linux launcher retest](../descriptors/README.md#remaining-new-timeout).
The earlier 104 ms timeout has no per-search timings. We cannot assign it
the same cause as any event in this study.

Each row in [audit.csv](audit.csv) represents a fresh rec-server JVM. We left
Redis, Elasticsearch 8.5.0 and a single CPU LR rank-engine worker running
between restarts. All four containers shared CPUs 32–47 on NUMA node 0.
The client used CPUs 88–91 and a Docker published loopback port. The host
was a shared Xeon Platinum 8469C running Linux 5.10.134-18.al8.x86_64.
Temurin 21.0.11 ran the candidate JARs and the launcher that prepares
1,024 descriptor slots. G1 used a 40 ms pause target. The 1–3 GiB heap
was an experimental setting. Cluster Compose sets the pause target and
leaves heap sizing to the JVM by default.

The driver checked rec-server readiness and the loaded model directly,
then ran the distribution's fixed item benchmark and strict sweep checker.
Each restart had 200 warmup and 2,000 measured requests at eight clients,
then 100 warmup and 8,000 measured requests at 64 clients. Each client
requested 12 items from scene 0. The live New index was present and empty.
The snapshot returned 50 hits. Live lookup uses those IDs to detect
overrides, including deletions. We kept the calls sequential and checked
that both ran once per measured request in the instrumented New runs.

The tables report the 8,000-request phase unless otherwise indicated.
The four event columns in [runs.csv](runs.csv) cover all phases, including
preconditioning. Client statistics use the benchmark's definitions.
Node timings use nearest-rank percentiles. Durations across the two
searches are added **per request** before calculating percentiles.
The JVM and client clocks were matched to wall time at phase boundaries.
The 10 ms Linux samples bracket each event and include other JVM threads.
NUMA hint counts cover the entire host.

### Timing boundaries

A temporary Byte Buddy agent measured the following intervals. Compare
configurations within the same probe version. Instrumentation can change
absolute timings. These hooks are absent from the application.

| [Stage](stages.csv) | Start and end |
|---|---|
| `node` | Entry and exit of NewNode.run, excluding the graph executor queue |
| `base_total`, `live_total` | Each EsService.search invocation |
| `prepare` | Search entry to the Apache HTTP client's connection request |
| `lease` | Connection request to allocation callback, including connection setup |
| `send_receive` | Allocation to receipt of HTTP headers, including ES work |
| `took` | Integer milliseconds reported by ES, already within the search time |
| `resume` | Receipt of headers to return of the typed search |
| `body` | Receipt of headers to the HTTP response completion callback |
| `wake` | Callback entry to return of synchronous RestClient.performRequest, including response handling and thread resumption |
| `decode` | REST return to typed search return, including deserialization, scheduling and any JVM pauses |

Probe 1 recorded the first seven rows. Probe 2 split `resume` into the last
three intervals. A blank field means the probe did not collect that metric.
Probe 3 added carrier CPU and runnable delay. Probe 4 counted
provider lookups and reused instances. The [per-run metrics](runs.csv)
identify the probe version and the actual pool and heap settings.
The graph owns the 100 ms deadline. A method may keep running past cancellation,
and the graph trace reports whole milliseconds. Use graph status to count
timeouts. A complete HTTP response can still hide a failed recall branch.

These runs cover serving with the bundled fixture. They exclude continuous
writes, live overrides, offline jobs, streaming, console traffic and browser
tests. The trials ran serially on one shared host. They cannot establish a
production failure rate or rule out other causes of delay.
