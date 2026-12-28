# Serving stability after JSON and Cluster warmup changes

## Local release check

On 2026-12-28 the final settings passed **205,500 requests** across nine
fresh JVMs. Two Cluster sweeps contributed 117,800 requests, six independent
Cluster burst sequences added 28,800, and one Standalone sweep contributed
58,900. These counts include 2,700 client warmup requests. They exclude
internal startup probes and earlier experiments.

Every request returned 12 distinct items. Each Cluster item had a finite
rank score. Graph counters matched the request counts with no failed,
cancelled or timed-out nodes. The result covers 20 blocking API workers.
See the [256-client transition](#where-the-long-requests-waited) for a
separate tail latency risk on the published port.

[Run audit](audit.csv) · [Per-level results](levels.csv) · [Graph timings](nodes.csv) · [Bursts](waves.csv)

## Warmup and admission

The two JSON changes below removed measurable contention. With 256 startup
probes all four Cluster sweeps passed, but one of six fresh services returned
five HTTP 500s in its first wave of 100 requests. In a-wave3, four Filter
timeouts, three Trigger timeouts and one New timeout overlapped across those
five requests. The remaining 47 waves on that service passed. The preceding
sweeps had already sent 2,200 requests before the seven measured levels.
That traffic changes how warm the JVM is when clients arrive together.

Cluster now runs 768 initial probes in batches of eight, followed by three
verification rounds under the live deadlines. It still admits eight graphs
at the start of a burst. It adds one slot per 96 successful completions,
reaching 20 after 1,152 under continuous demand. With 256 probes those
intervals were 32 and 384. These two effects change together. Standalone
keeps serial startup.

[Fresh JVMs](restarts.csv) include three 256-probe and three 768-probe
sequences on each Cluster CPU set. Each sequence starts 100 new connections
together eight times, with 300 ms idle between waves. A second client
process then runs 40 waves at 250 ms idle from offset 40,500. Nine additional
short runs per setting **on each CPU set** used just the first eight waves
and enabled JVM safepoint and GC logging. We tested 256 then 768 on a and
reversed that order on b. These are separate from the matched rows below.

Each cell for time is the median of the three per-run measurements.

| CPU set | Initial probes | Startup (s) | First wave P99 (ms) | First wave mean graph time (ms) | Complete first replies |
|---|---:|---:|---:|---:|---:|
| a | 256 | 10.72 | 750.7 | 61.4 | 295/300 |
| a | 768 | 15.15 | 742.7 | 54.9 | 300/300 |
| b | 256 | 10.54 | 743.5 | 60.2 | 300/300 |
| b | 768 | 14.52 | 667.5 | 48.9 | 300/300 |

Across all 24 restarts per setting, the median time from JVM start to
the last probe rose from 10.63 to 14.51 seconds. Median first-wave P99
fell from 731.2 to 679.1 ms. The 18 additional short runs at 768 probes
returned 14,400 complete ranked lists. They are excluded from the nine-run
release total. One Filter execution including queue time still reached 44 ms
against 50 ms in a-start2. In a-final, New reached 91 ms against 100 ms.
Keep graph counters in the acceptance check even if every HTTP response
is successful.

Startup time is the estimated interval from JVM start to the last
verification trace. The first wave started after the driver observed
readiness. The tests show the cost of extra startup work and the outcome
of repeated bursts. They cannot establish the single cause of an
intermittent timeout or guarantee future success. The largest individual
wave P99 in the six final burst sequences was 755 ms. The additional
a-longer6 control recorded a first-wave P99 of 1,581 ms with all 100
responses complete. Include cold connection latency in deployment testing.

## Sizing the service

Rows marked final use the 768-probe Cluster setting or the unchanged
Standalone setting. The other four Cluster rows retain the 256-probe control.
Each row includes 200 warmup and 2,000 timed requests at eight clients, then
100 warmup and 8,000 timed requests at each of 8, 16, 24, 32, 64, 128 and 256
clients. Peak valid QPS is the highest timed throughput in the seven-level
sweep. Percentiles below are per run, in milliseconds.

| Mode and run | Peak QPS | Clients at peak | P99 at 24 | P99 at 64 | P99 at 128 | P99 at 256 |
|---|---:|---:|---:|---:|---:|---:|
| Cluster a-final | 293.31 | 24 | 139.62 | 362.92 | 691.57 | 1,254.16 |
| Cluster b-final | 312.47 | 24 | 125.91 | 334.15 | 596.22 | 1,198.04 |
| Standalone s-final | 368.78 | 256 | 94.27 | 208.76 | 381.63 | 731.63 |
| Cluster a-verify1 | 299.51 | 64 | 162.77 | 337.51 | 558.08 | 3,193.21 |
| Cluster a-verify2 | 303.13 | 24 | 129.02 | 322.27 | 534.67 | 989.26 |
| Cluster b-verify1 | 314.15 | 64 | 132.15 | 293.51 | 528.67 | 1,261.00 |
| Cluster b-verify2 | 311.95 | 128 | 127.66 | 312.89 | 541.47 | 1,035.66 |

Start with 16–24 clients on comparable hardware. Both final Cluster runs
peaked at 24 clients. Standalone gained less than one additional valid
request per second from 24 to 256 clients. Its P99 rose from 94 to 732 ms.
In Cluster the longer ramp also carried a cost at 128 clients. P99 rose to
596–692 ms from 529–558 ms across the four controls. Shared-host noise
and run order limit the comparison. Set capacity against a latency target. Standalone and Cluster run different graphs.
Use the [matched version tests](../../README.md) for release comparisons.

### Where the long requests waited

In a-verify1 all 101 requests over 1.5 seconds started among the first
256 timed requests at the 256-client step. For this cohort the client P99
was 3,429 ms, estimated time before graph execution had P99 3,379 ms and
graph duration had P99 89 ms. In the remaining 7,744 requests client P99
was 974 ms. The original 3,193 ms level percentile includes all 8,000 timed samples.
The other three 256-probe Cluster runs had no request over 1.5 seconds at this step.

The [transition breakdown](transition.csv) aligns client monotonic time
with UTC at the start and end of the sweep. It estimates graph start by
subtracting graph duration from the trace timestamp. The interval includes
connection setup, forwarding, server admission and logging uncertainty.
Percentiles are computed independently and do not add up. The [earlier
forwarding test](../descriptors/README.md#the-published-port-can-add-a-separate-delay)
found delays on published Docker ports. This run did not isolate their
contribution. A clean graph audit does not guarantee a client latency SLO.

In a [separate connection test](connect.csv), the three warm stacks
each handled 12 waves of 256 new connections with 350 ms idle. All 9,216
requests returned complete lists with clean graphs. In the first wave on
b, 132 requests exceeded 1.5 seconds. Three client connection calls took
over two seconds. The Docker proxy had 82 pending connections in one
sample and its descriptor table grew from 1,024 to 2,048 slots by the
next sample about two seconds later. Maximum connection time on a was 32 ms. These measurements include client
scheduling and do not isolate kernel or proxy time. The earlier slow
a-verify1 transition lacked a proxy trace. Check the actual ingress path
before sizing for connection churn.

## Two sources of contention

### Elasticsearch provider lookup

The [earlier experiment](../new-node/README.md) reused a provider in a Java
agent. The candidate keeps Elasticsearch client and server at 8.5.0, uses
JSON-P API 2.1.3 with Parsson 1.1.7 and selects the provider class once at
startup. An explicit JVM provider property takes precedence. No agent or
shared provider instance is required.

A separate 32-worker control used the updated libraries and switched only
the provider property. Each fresh JVM ran the same eight-client lead-in
and one 64-client step. Flight Recorder captured monitor entries waiting at
least 10 ms from JVM startup.

| Provider selection | ES waits | Of which New | Valid QPS | Client P99 (ms) |
|---|---:|---:|---:|---:|
| Automatic discovery | 4,993 | 1,063 | 269.11 | 367.71 |
| Explicit Parsson | 0 | 0 | 289.56 | 355.36 |

[Monitor counts](monitors.csv) cover each recording. QPS and P99 cover
only the 8,000 timed requests at 64 clients. Both controls passed. One pair
cannot establish a general throughput improvement.

### Redis item decoding in Combine

With the provider fix alone, three of four Cluster sweeps passed. In
b-full20, six requests at eight clients failed with HTTP 500. All six reached
the 150 ms Combine deadline. Rank, Operation and Collector each recorded six
downstream failures. These 24 graph events represent six failed requests.
The failed interval did not overlap a logged JVM safepoint.

A Combine task decodes many item values in one Redis MGET. The default
Jackson 3 recycler repeatedly accessed a shared deque. The Spring-managed
JSON mapper now reuses parser buffers on the current thread. Virtual threads
can reuse buffers throughout the batch. The service still reads fresh Redis
values and applies the same filtering, ranking and deadlines.

[Execution samples](deque.csv) compare four runs with the shared deque
(b-diag1–4) and two with thread-local buffers (b-tuned1–2). Each used a fresh
JVM, 20 workers, eight clients, the same lead-in and 100 warmup plus 6,500
timed requests. The profile covers startup and both phases. The values below
are arithmetic means of the timed phase metrics, including the per-run P99.

| Recycler | MGET samples in the deque | Combine mean (ms) | Server CPU (s) | Valid QPS | Client P99 (ms) |
|---|---|---:|---:|---:|---:|
| Shared | 811–975 per run | 6.92 | 115.41 | 189.58 | 62.39 |
| Thread-local | 0 in both runs | 5.56 | 106.68 | 192.75 | 59.06 |

Mean Combine time fell 19.6% and rec-server CPU time fell 7.6%. Sampling
shows a reduction in contention. It cannot prove that deque contention
caused the earlier six failures. The four additional a-profile runs in the
audit sampled thread CPU time on the other CPU set and are excluded from
these means.

## Reproduction and limits

- The host was a Xeon Platinum 8469C. Each isolated serving stack shared 16
  logical CPUs among rec-server, Redis, Elasticsearch and, in Cluster, one CPU
  rank worker. The CPU sets were 32–47 (a), 48–63 (b) and 0–15 (s). Some runs
  overlapped on separate cores. The host and memory system were shared.
- The audit labels final runs as `candidate`. They used the bundled synthetic
  data, a fresh Temurin 21 JVM per restart, the container launcher, the Compose
  pause target of 40 ms and default heap sizing. The ES pool stayed at 24.
  Cluster had the published New snapshot and an empty live index. The
  provider and buffer profiles and the provider-only sweeps used a
  1–3 GiB heap with safepoint logging. The 256- and 768-probe burst
  comparison and matching sweeps used default JVM heap sizing. Only the
  provider controls and profiles enabled Flight Recorder.
- The [benchmark protocol](../../../../README.md#burst-validation) used
  loopback Docker ports. The isolated serving harness checked the warmed
  item route and, in Cluster, the loaded rank model directly. The request
  generator, five-second socket timeout and graph checks were unchanged.
  Run `python3 -m benchmark.reporting.check_sweep` on both output directories. Use a fresh service
  process for each burst sequence.
- Node timings include queue and execution time in integer milliseconds,
  pooled over each run including warmup. The graph row is elapsed graph
  duration. The status counters decide whether a node timed out.
- Streaming, offline publication and browser tests ran in [separate
  environments](../../../../../release/VALIDATION.md). The sweeps measure
  the serving path with a fixed fixture. They do not establish a production
  failure rate or the performance of an arbitrary deployment.
