# OpenRec v0.2.2-dev item recommendation benchmark

At **24 Standalone clients**, valid QPS rose **57.8%** over v0.2.1 while
P99 fell from **112.14 to 82.47 ms**. Across two sweeps from 16 to 128 clients,
the [stability update](#standalone-stability-update) reduced HTTP 500
responses from **672 to 20 in 80,000 requests** versus the initial v0.2.2 build.
The extra **256-client** level regressed to **1,071 failures in 8,000**.

We chose each mode's best qualifying load from the [v0.2.1 confirmation](../v0.2.1/README.md)
before testing v0.2.2-dev. Those reference points were 24 Standalone and 16
Cluster clients. We also show the adjacent Standalone levels.

| Mode | Clients | Valid QPS | Change | Valid responses / 8,000 | P99 (ms) |
|---|---:|---:|---:|---:|---:|
| Standalone | 16 | 254.96 → 374.87 | +47.0% | 7,964 → 7,998 | 95.75 → 60.16 |
| Standalone | 24 | 265.52 → 419.12 | +57.8% | 7,998 → 8,000 | 112.14 → 82.47 |
| Standalone | 32 | 260.94 → 416.02 | +59.4% | 7,954 → 8,000 | 169.87 → 108.02 |
| Cluster | 16 | 129.30 → 265.91 | +105.7% | 7,982 → 7,941 | 231.99 → 177.07 |

Standalone retrieves candidates, filters them, applies list rules and records
synthetic exposures. Cluster adds a call to a CPU ranking worker and combines
predicted scores with recall scores. It also supports client feedback, streaming
updates, scheduled workflows and model releases. These background jobs sit
outside the measured API call. The extra online work and stricter checks make
a throughput difference between modes expected. Choose the deployment for the
features you need and track performance changes **within that mode**.

## How to read these comparisons

- Version arrows go from v0.2.1 to v0.2.2-dev at the same concurrency. Each pair
  uses the same ordered list of users, input files, model bundle, graph and
  request budgets. Deployments ran separately on a shared machine. See
  [scope and reproduction](#scope-and-reproduction) for topology differences.
- Valid QPS counts responses that pass the [item-v1 checks](../../README.md#workload-and-measurement)
  per second. Cluster requires a finite ranking score for every item. P95 and
  P99 include failed requests. An open circle marks a level below 99% valid.
  A dash withholds a throughput percentage if either version missed that threshold.
- Version comparisons use the first complete fixed sweep after each probe, including
  slow or failing levels. Additional runs are listed separately. A plateau locates
  a range worth investigating. It gives no guarantee of production capacity.
- The [initial v0.2.2-dev report](initial/README.md) preserves the previous
  Standalone results, earlier tuning experiments and pre-optimization checks.
  The current report updates Standalone. The Cluster performance data is unchanged.

## Standalone · 0.2.1 → 0.2.2-dev

Matched 5 levels at 8,000 requests each. Δ QPS requires both valid rates to reach 99.00%.

| Clients | Valid QPS | Δ QPS | Valid rate | P95 (ms) | P99 (ms) |
|---:|---:|---:|---:|---:|---:|
| 16 | 254.96 → 374.87 | +47.0% | 99.550% → 99.975% | 73.57 → 53.42 | 95.75 → 60.16 |
| 24 | 265.52 → 419.12 | +57.8% | 99.975% → 100.000% | 103.26 → 72.23 | 112.14 → 82.47 |
| 32 | 260.94 → 416.02 | +59.4% | 99.425% → 100.000% | 134.25 → 96.32 | 169.87 → 108.02 |
| 64 | 253.77 → 415.46 | — | 98.600% → 99.888% | 271.68 → 176.37 | 489.78 → 189.60 |
| 128 | 259.88 → 423.63 | +63.0% | 99.200% → 99.963% | 500.50 → 329.19 | 981.01 → 344.51 |

![Standalone throughput and P99 by version at identical client counts](standalone-comparison.svg)

Discovery stopped at 128 clients. With 32, 64 and 128 clients, valid QPS
was 396.51, 394.79 and 396.50 respectively. All 8,000 timed probe requests passed.
At the 128-client step, 49 of 100 **warmup** requests failed. The server
took 1,918 ms to reach an `ICBufferFull` safepoint during that warmup, which
overlapped 27 of the failures. The four main runs had no other warmup failures.
As in v0.2.1 the benchmark records warmups separately from the timed samples.

The longer sweep reached 419.12 valid QPS at 24 clients. Moving to 128 clients
added just 1.1% throughput while P99 more than quadrupled. On this machine,
**24–32 clients** gave a useful balance of throughput and latency.

[Discovery](standalone.json) · [Curve](standalone.svg) · [Confirmation](standalone-confirm.json)
· [v0.2.1 confirmation](../v0.2.1/standalone-confirm.json)

## Standalone stability update

Here the arrows compare the **initial build → stability update**, using the same
sequence of clients and users. Each row includes 8,000 timed requests per build.
Every invalid request returned HTTP 500. Client timeouts and incomplete lists
were both zero. The service can return an error when an internal node times out
well before the five-second client timeout.

### First fixed sweep

| Clients | Valid QPS | HTTP 500 | P95 (ms) | P99 (ms) | P99 change |
|---:|---:|---:|---:|---:|---:|
| 16 | 322.00 → 374.87 | 5 → 2 | 68.53 → 53.42 | 82.32 → 60.16 | -26.9% |
| 24 | 345.31 → 419.12 | 85 → 0 | 92.99 → 72.23 | 123.65 → 82.47 | -33.3% |
| 32 | 362.26 → 416.02 | 36 → 0 | 114.74 → 96.32 | 136.40 → 108.02 | -20.8% |
| 64 | 346.94 → 415.46 | 93 → 9 | 214.63 → 176.37 | 865.32 → 189.60 | -78.1% |
| 128 | 347.69 → 423.63 | 83 → 3 | 440.00 → 329.19 | 2142.04 → 344.51 | -83.9% |

![Standalone throughput and P99 before and after the stability update](standalone-stability.svg)

Failures fell from 302 to 14 out of 40,000 attempts. We observed two candidate
merge timeouts at 16 clients and 12 blacklist timeouts across 64 and 128 clients.
The 24-client reference load passed with 8,000 complete responses. The same
load previously fell short of 99% valid in both sweeps.

[Initial confirmation](initial/standalone-confirm.json) · [Updated confirmation](standalone-confirm.json)

### Repeat through 256 clients

| Clients | Valid QPS | HTTP 500 | P95 (ms) | P99 (ms) | P99 change |
|---:|---:|---:|---:|---:|---:|
| 16 | 322.62 → 383.37 | 95 → 0 | 62.16 → 51.27 | 173.85 → 56.70 | -67.4% |
| 24 | 367.34 → 426.65 | 95 → 6 | 79.74 → 71.12 | 308.70 → 82.60 | -73.2% |
| 32 | 349.29 → 434.08 | 69 → 0 | 107.88 → 91.22 | 261.88 → 101.99 | -61.1% |
| 64 | 360.57 → 429.90 | 29 → 0 | 197.89 → 166.97 | 288.14 → 175.95 | -38.9% |
| 128 | 380.97 → 433.04 | 82 → 0 | 375.94 → 317.69 | 1307.26 → 331.45 | -74.6% |
| 256 | 341.30 → 366.12 | 116 → 1071 | 1639.35 → 713.68 | 2514.28 → 729.68 | -71.0% |

Through 128 clients, failures fell from 370 to six in 40,000 requests.
The repeat peaked at **434.08 valid QPS at 32 clients**. The 24-client level
had six blacklist timeouts and 99.925% valid responses.

At 256 clients, **86.6125%** of requests passed. All 1,071 errors came back
within 2.955 seconds. The graph recorded 1,053 blacklist, 1,047 exposure
filter and 1,044 trigger timeouts. These counters can overlap within a request.
The server logged interrupted Redis reads and connection attempts. The longest
rec-server and Elasticsearch safepoints were 18.78 and 5.13 ms. We could not
establish what initiated this burst. Including this level, the two fixed
sweeps had **1,091 failures in 88,000 requests**, up from **788**. The lower
P99 at 256 clients includes failed requests. P99 among successful requests
was 688.13 ms and P99 among errors was 743.68 ms.

[Initial repeat](initial/standalone-repeat.json) · [Updated repeat](standalone-repeat.json)
· [Extended curve](standalone-repeat.svg)

### Continuous run at 24 clients

We kept the deployment running after the repeat, warmed up with 250 requests
and sent another 48,000 without retries. This separate run lasted
110.27 seconds. It checks short-term stability at the reference load.
The graph recorded 13 blacklist timeouts. Longer tests are needed to estimate
reliability over hours or days.

| Valid responses | Valid rate | Valid QPS | P50 | P95 | P99 | HTTP 500 |
|---:|---:|---:|---:|---:|---:|---:|
| 47,987 / 48,000 | 99.973% | 435.18 | 54.07 ms | 69.41 ms | 78.65 ms | 13 |

[Continuous run and graph counters](standalone-sustained.json)

### What failed and what changed

The [initial Standalone sweeps](initial/README.md) missed 99% valid at both
24 and 128 clients. Several groups of requests failed together even when the
Elasticsearch GC log showed short collection pauses. We collected JVM safepoint
logs from **both** services. A safepoint can include a long wait for running
threads to stop before collection or other JVM work can proceed.

In a separate 25,000-request diagnostic run, 235 of 289 failed requests overlapped
a safepoint lasting at least 20 ms. At 64 clients, rec-server spent 1,343 ms
reaching a cleanup safepoint. At 128 clients Elasticsearch spent 1,107 ms
getting to a safepoint and about 4 ms at it. The host showed recurring bursts
of kernel CPU activity and scheduling delays. Overlap alone cannot identify
the cause of any particular timeout.

Two changes address the observed behavior.

- On large local Linux hosts, [Standalone startup](../../../deploy/standalone/README.md#cpu-placement-on-large-linux-hosts)
  can place rec-server and Elasticsearch on one NUMA node. Here the two containers
  shared logical CPUs `0-23`, each on a distinct physical core. This restricts
  where they run. Other processes may still use those cores. The old deployment
  could schedule across all 192 logical CPUs. Cluster keeps its previous placement.
- The shared graph executor cancels a node's timer as soon as it finishes and removes
  it from the queue. A timer used to retain the node's candidate data until its
  deadline. A node finishing before its timer is armed now skips scheduling.
  We retained all request and graph timeouts, the full recall budget, G1, the
  40 ms rec-server pause target, 20 API threads and the 256-entry queue.

#### Control runs

We varied CPU placement on the **same earlier server build** (`59df790`). At each
of 16, 24, 32, 64 and 128 clients we sent 500 warmups followed by 5,000 timed
requests. The host, input files, graph, model, application code and JVM options
were the same. The later run reused indexes and accumulated exposures, and the
application was restarted. These are diagnostic runs with different cache histories.

| Earlier build | HTTP 500 / 25,000 | P99 at 24 | P99 at 128 | Longest rec-server safepoint |
|---|---:|---:|---:|---:|
| All host CPUs | 289 | 120.64 ms | 2,136.99 ms | 2,056.30 ms |
| CPUs 0–23 | 7 | 86.75 ms | 321.41 ms | 18.05 ms |

CPU placement accounts for much of the observed improvement on this machine.
The graph fix also reduced how much data stayed reachable through the scheduler.
At 24 clients with the same CPU list, median used heap immediately after a young
collection was 316 MiB on the earlier build and 55 MiB in the updated confirmation.
The test lengths and exposure history differed. Heap occupancy includes other objects
and varies across runs.

The [diagnostic data](standalone-stability.json) includes these controls and
the other trials. Limiting GC workers alone or switching rec-server to generational
ZGC still left individual levels below 99% valid. We also tested smaller JVM
processor counts and lower log volume. None of those tuning options is required
by the final deployment. For the safepoint columns we aligned the UTC timestamps
in the JVM logs with the monotonic client clock on the same host. We used
Elasticsearch's GC log and added `-Xlog:gc,safepoint:file=/tmp/openrec-gc.log:utctime,level,tags`
to rec-server for observation. The startup defaults do not enable this extra log.

In the updated discovery, confirmation, repeat and continuous run, neither
JVM logged a safepoint of 20 ms or more within the measured windows.
Long pauses can still occur. In a separate 256-client run after a restart,
Elasticsearch recorded a 742 ms safepoint.

### Checking the 256-client burst

We restarted the Standalone services with the same data and replayed 256
clients three times, each with 1,000 warmups and 48,000 timed requests. Redis
first used the host default. In the second run it shared CPUs 0–23 with the
two JVMs. For the third we restored access to all 192 logical CPUs. We kept
the JVMs on CPUs 0–23 throughout. Each invocation started a new user cursor.

| Redis placement | Valid / 48,000 | Valid rate | Valid QPS | P99 (ms) | Max PING (ms) | Warmup failures / 1,000 |
|---|---:|---:|---:|---:|---:|---:|
| [Default after restart](standalone-256.json) | 47,963 | 99.923% | 420.94 | 746.63 | 18.38 | 47 |
| [Redis on CPUs 0–23](standalone-256-redis-cpus.json) | 47,990 | 99.979% | 428.02 | 631.07 | 9.50 | 0 |
| [All CPUs restored](standalone-256-repeat.json) | 47,997 | 99.994% | 452.61 | 592.56 | 5.39 | 0 |

All three timed runs passed 99%. The first included a long Elasticsearch pause.
The Redis main thread spent 5.79 ms, 3,772.33 ms and 12.31 ms waiting to run
in the three windows. We left Redis placement unchanged because restricting
it increased scheduling delays without a consistent advantage in request
success. These follow-ups did not reproduce the burst. **256 clients remains
an unreliable operating point** for this deployment.

We timed PING on a separate persistent loopback connection, waiting 10 ms
between responses and the next request. The maximum includes client and
network delays. We also sampled the Redis main thread's Linux `schedstat`
run queue wait time. Both statistics cover the timed window only.
These are separate diagnostics with growing exposure history. The first run
also overlapped the end of the Cluster smoke check. None replaces the
original 256-client point.

To repeat a single stress run, use the following command after startup.

```bash
./benchmark/run.sh standalone --fixed --concurrency 256 --warmup 1000 --requests 48000
```

## Cluster · 0.2.1 → 0.2.2-dev

Matched 6 levels at 8,000 requests each. Δ QPS requires both valid rates to reach 99.00%.

| Clients | Valid QPS | Δ QPS | Valid rate | P95 (ms) | P99 (ms) |
|---:|---:|---:|---:|---:|---:|
| 8 | 115.18 → 171.21 | +48.6% | 99.963% → 99.388% | 133.30 → 56.77 | 165.35 → 76.31 |
| 12 | 123.23 → 221.99 | — | 99.487% → 91.312% | 185.43 → 66.25 | 217.04 → 86.35 |
| 16 | 129.30 → 265.91 | +105.7% | 99.775% → 99.263% | 210.56 → 84.09 | 231.99 → 177.07 |
| 20 | 130.78 → 307.30 | — | 97.862% → 99.237% | 241.70 → 101.43 | 261.62 → 173.21 |
| 24 | 124.14 → 278.09 | — | 91.412% → 98.562% | 253.99 → 116.63 | 266.59 → 291.49 |
| 28 | 75.38 → 298.93 | — | 58.850% → 98.800% | 261.95 → 124.61 | 294.78 → 297.32 |

![Cluster throughput and P99 by version at identical client counts](cluster-comparison.svg)

At **16 clients**, valid throughput increased **105.7%**. P95 fell from 210.56
to 84.09 ms and P99 from 231.99 to 177.07 ms. Valid responses fell from
7,982 to 7,941 of 8,000. The new run recorded 39 HTTP 500 responses and
20 missing ranks. Both versions passed the threshold.

The best passing level in this sweep was **307.30 valid QPS at 20 clients**.
At 28 clients, missing ranks fell from 3,269 to zero, but 96 HTTP 500 responses
kept the valid rate below 99%. P99 rose at both 24 and 28 clients. The extra
32-client level recorded 278.42 valid QPS, 149 HTTP 500 responses and P99
of 532.47 ms.

In the short 32-client probe, v0.2.1 returned 904 responses without ranking
scores. This build returned one without scores and 77 HTTP 500 responses.
Discovery continued to 256 clients, where P99 reached 954.49 ms. The probe
and confirmation use different request counts, so compare them separately.

[Probe](cluster.json) · [Discovery curve](cluster.svg) · [Confirmation](cluster-confirm.json)
· [v0.2.1 confirmation](../v0.2.1/cluster-confirm.json)

### Checking variability and saturation

The first fixed sweep recorded 695 HTTP 500 responses at 12 clients. Of these,
680 started within four seconds. Redis logged a 491 ms read in the same window.
Several graph nodes timed out. The timing alone cannot establish the cause.
We repeated the full sweep on the same running deployment and extended it to
256 clients. The table above retains the original observations.

| Clients | Valid QPS | Valid rate | HTTP 500 | Missing rank | P99 (ms) | Rank CPU |
|---:|---:|---:|---:|---:|---:|---:|
| 8 | 177.81 | 99.862% | 6 | 5 | 65.96 | 37.1% |
| 12 | 247.11 | 99.750% | 20 | 0 | 81.70 | 51.3% |
| 16 | 268.50 | 99.275% | 58 | 0 | 155.01 | 56.9% |
| 20 | 321.14 | 99.912% | 7 | 0 | 121.35 | 69.0% |
| 24 | 298.93 | 98.875% | 90 | 0 | 230.06 | 65.7% |
| 28 | 314.48 | 99.888% | 9 | 0 | 163.66 | 67.8% |
| 32 | 286.39 | 98.713% | 33 | 70 | 357.39 | 68.2% |
| 64 | 305.72 | 99.475% | 42 | 0 | 375.31 | 66.3% |
| 128 | 296.91 | 99.200% | 59 | 5 | 1207.04 | 64.9% |
| 256 | 296.77 | 99.438% | 45 | 0 | 1775.99 | 63.7% |

At 12 clients the repeat had 20 failures. At 16 clients it reached 268.50
valid QPS, close to the first 265.91. Both sweeps peaked at 20 clients.
The rate fluctuated at higher loads. For example, 28 clients missed the 99%
threshold in the first sweep and passed it in the second.

In the extended run, increasing load from 20 to 256 clients kept throughput
near 300 valid QPS while P99 rose from 121.35 to 1,775.99 ms. The API worker
queue can add time before the 1,000 ms graph deadline starts. At 20 clients,
the ranking container used about 69% of one logical CPU. At 24 clients, the
graph logged 29 merge timeouts and timeouts in several recall nodes. Profiling
those stages and queueing is a useful next step for this deployment.

[Repeat JSON](cluster-repeat.json) · [Extended curve](cluster-repeat.svg) · [Container CPU](cluster-repeat-cpu.json)

## Other changes since v0.2.1

- Vector searches retrieve the candidate ID from Elasticsearch keyword doc values.
  They keep the same query vectors, nearest-neighbor budget, result order and scores.
  Candidate merging decodes Redis MGET values directly into item records. The server
  still checks availability, negative feedback and exposure history on every request.
- The Elasticsearch HTTP and Redis pools allow 24 connections each. Compose sets a
  40 ms GC pause target for rec-server. These are resource and scheduling changes.
  Both versions use a 1,000 ms request deadline, the same graph definitions and
  unchanged per-node timeouts, including 50 ms for combining candidates and
  200 ms for ranking.
- Cluster uses one CPU worker with the same default LR model. A typed response
  serializes the score batch. For compatible models, the new endpoint skips sending
  per-candidate context maps. Rank-engine checks the model snapshot used for that
  request. A context-dependent model or an older engine triggers a full request.
  Scores remain mandatory on every result. No extra ranking workers or GPUs were added.
- Standalone Compose uses 20 blocking API threads and the existing 256-entry
  queue. The [earlier trials](initial/README.md#what-changed) cover the choice
  of 20 threads and the first Cluster correctness check.

## Scope and reproduction

Measured on 2026-12-27 on the shared Linux host used for v0.2.1, with two Intel
Xeon Platinum 8469C CPUs, 96 physical cores, 192 logical CPUs and 1,007 GiB RAM.
The client used Python 3.13.13 over loopback HTTP/1.1. Rec-server ran on Temurin
21.0.11. We used the same 10,000 users, 10,000 items, 143,488 events, build 19
model bundle and catalog 18. The summaries record input hashes and
the rec-server revision. The final Cluster summaries also record rank-engine
`7e26e6f`. The Standalone results use rec-server
`b6211e7`. The initial Standalone and published Cluster results use `59df790`.
We also checked item and user recommendations in both modes with the updated
graph executor. Those smoke tests do not measure Cluster capacity.

All development runs used isolated Docker networks, loopback ports and storage,
with applications built from local sources and existing image dependencies.
The online path used Redis and Elasticsearch. The Cluster benchmark also ran
rank-engine and the Airflow API with its database for console health checks.
Elasticsearch disk thresholds were adjusted for the shared filesystem.
The historical v0.2.1 baseline used the full deployment scripts. Topology,
CPU placement and other work on the host can affect the results. We excluded
concurrent streaming, training and scheduled jobs from the development runs.

The [item-v1 protocol](../../README.md) cycles through 3,401 eligible users and
requests 12 items. Each new probe started with fresh storage. Each level used
100 warmups and 1,000 timed requests in discovery, then 250 warmups and 8,000
timed requests in the fixed sweeps. The repeat retained caches and accumulated
exposures. The four updated Standalone runs include 144,000 timed requests and
3,800 warmups. Every valid response returned 12 items. Graph execution counts
matched timed attempts at every level. Diagnostic trials are separate.

The Cluster repeat sampled each container's Linux `cpuacct.usage` once per
second. Container CPU time divided by elapsed time gives the average usage
between the first and last samples in the timed window. 100% means one logical CPU.

Run the following on separate, fresh sample deployments from the distribution root.
Use `./standalone/start.sh` or `./cluster/start.sh` to include all platform services.
Use the [comparison commands](../../README.md#compare-versions) to regenerate the
matched tables and charts.

```bash
# Standalone
./benchmark/run.sh standalone
./benchmark/run.sh standalone --fixed --concurrency 16 24 32 64 128 --warmup 250 --requests 8000
./benchmark/run.sh standalone --fixed --concurrency 16 24 32 64 128 256 --warmup 250 --requests 8000
./benchmark/run.sh standalone --fixed --concurrency 24 --warmup 250 --requests 48000

# Cluster
./benchmark/run.sh cluster
./benchmark/run.sh cluster --fixed --concurrency 8 12 16 20 24 28 32 --warmup 250 --requests 8000
./benchmark/run.sh cluster --fixed --concurrency 8 12 16 20 24 28 32 64 128 256 --warmup 250 --requests 8000
```

The first Cluster sweep appends 32 clients to the v0.2.1 schedule. Each mode’s
repeat starts a fresh user cursor on its warmed deployment and extends to
256 clients. A fixed sweep exits with code 1 if any level misses the valid-rate
threshold. The driver still writes all results, including failures and missing ranks.
