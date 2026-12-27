# Initial v0.2.2-dev measurements

This archive preserves the measurements taken before the Standalone stability
changes. See the [updated report](../README.md) for the new deployment and
the comparison against these results.

Compare each mode with its own [v0.2.1 baseline](../../v0.2.1/README.md). We fixed
the reference load **before** measuring the new code. For each mode we used the
highest valid QPS in the v0.2.1 confirmation sweep with at least 99% valid requests.

We include the adjacent Standalone levels because its 24-client reference
missed the valid-rate threshold in both sweeps.

| Mode | Clients | Valid QPS | Change | Valid responses / 8,000 | P99 (ms) |
|---|---:|---:|---:|---:|---:|
| Standalone | 16 | 254.96 → 322.00 | +26.3% | 7,964 → 7,995 | 95.75 → 82.32 |
| Standalone | 24 | 265.52 → 345.31 | — | 7,998 → 7,915 | 112.14 → 123.65 |
| Standalone | 32 | 260.94 → 362.26 | +38.8% | 7,954 → 7,964 | 169.87 → 136.40 |
| Cluster | 16 | 129.30 → 265.91 | +105.7% | 7,982 → 7,941 | 231.99 → 177.07 |

Standalone retrieves candidates, filters them, applies list rules and records
synthetic exposures. Cluster adds a call to a CPU ranking worker and combines
predicted scores with recall scores. It also supports client feedback, streaming
updates, scheduled workflows and model releases. These background jobs sit
outside the measured API call. The extra online work and stricter checks make
a throughput difference between modes expected. Choose the deployment for the
features you need and track performance changes **within that mode**.

## How to read these comparisons

- Each arrow goes from v0.2.1 to v0.2.2-dev at the same concurrency. Each pair
  uses the same ordered list of users, input files, model bundle, graph and
  request budgets. Deployments ran separately on a shared machine. See
  [scope and reproduction](#scope-and-reproduction) for topology differences.
- Valid QPS counts responses that pass the [item-v1 checks](../../../README.md#workload-and-measurement)
  per second. Cluster requires a finite ranking score for every item. P95 and
  P99 include failed requests. An open circle marks a level below 99% valid.
  A dash withholds a throughput percentage if either version missed that threshold.
- Version comparisons use the first complete fixed sweep after each probe, including
  slow or failing levels. Additional runs are listed separately. A plateau locates
  a range worth investigating. It gives no guarantee of production capacity.
- The final default configurations handled 241,000 timed requests and 8,700
  warmups across both modes. All valid lists contained 12 items. Graph execution
  counts matched timed attempts at every level. Driver CPU use stayed below 10%
  of one logical CPU. These totals exclude tuning experiments and earlier builds.

## Standalone · 0.2.1 → 0.2.2-dev

Matched 5 levels at 8,000 requests each. Δ QPS requires both valid rates to reach 99.00%.

| Clients | Valid QPS | Δ QPS | Valid rate | P95 (ms) | P99 (ms) |
|---:|---:|---:|---:|---:|---:|
| 16 | 254.96 → 322.00 | +26.3% | 99.550% → 99.938% | 73.57 → 68.53 | 95.75 → 82.32 |
| 24 | 265.52 → 345.31 | — | 99.975% → 98.938% | 103.26 → 92.99 | 112.14 → 123.65 |
| 32 | 260.94 → 362.26 | +38.8% | 99.425% → 99.550% | 134.25 → 114.74 | 169.87 → 136.40 |
| 64 | 253.77 → 346.94 | — | 98.600% → 98.838% | 271.68 → 214.63 | 489.78 → 865.32 |
| 128 | 259.88 → 347.69 | — | 99.200% → 98.963% | 500.50 → 440.00 | 981.01 → 2142.04 |

![Standalone throughput and P99 by version at identical client counts](standalone-comparison.svg)

At **16 clients**, valid QPS rose 26.3%. At the **24-client** reference point,
the first run had 85 HTTP 500 responses, five too many for the 99% threshold.
P95 improved but P99 increased by 11.51 ms. The graph recorded 55 merge
timeouts along with timeouts in several recall nodes.

At **32 clients**, valid QPS rose 38.8% and P99 fell 19.7%. Failures dropped
from 46 in v0.2.1 to 36. The intermediate build with 32 API threads had
288 failures at this load, including 282 recorded merge timeouts. With 20
threads the graph recorded 34 merge timeouts. Limiting active work traded
some peak throughput for more valid responses at the same load.

[Probe](standalone.json) · [Discovery curve](standalone.svg) · [Confirmation](standalone-confirm.json)
· [v0.2.1 confirmation](../../v0.2.1/standalone-confirm.json) · [Container CPU](standalone-confirm-cpu.json)

### Checking variability and saturation

Discovery stopped at 128 clients. From 32 to 64 clients, valid QPS increased
by less than 1% and P99 rose from 141.56 to 257.81 ms. In the first long
sweep P99 reached 865.32 ms at 64 clients. Because the 24-client result was
close to the threshold, we repeated the sweep and added 256 clients on the
same instance, keeping accumulated exposure history.

| Clients | Repeat valid QPS | Valid / 8,000 | P99 (ms) | Longest ES pause (ms) |
|---:|---:|---:|---:|---:|
| 16 | 322.62 | 7,905 | 173.85 | 1,122.13 |
| 24 | 367.34 | 7,905 | 308.70 | 867.87 |
| 32 | 349.29 | 7,931 | 261.88 | 67.53 |
| 64 | 360.57 | 7,971 | 288.14 | 4.52 |
| 128 | 380.97 | 7,918 | 1,307.26 | 1,086.14 |
| 256 | 341.30 | 7,884 | 2,514.28 | 794.39 |

At 16 clients, throughput was stable but the repeat missed 99% valid.
The 32-client level passed both times. Its repeat P99 exceeded the historical
169.87 ms, despite the improvement in the first sweep. At 24 and 128 clients
both runs fell below 99% valid. In each of those four windows, Elasticsearch
logged at least one JVM pause longer than 300 ms. Other nodes also timed out.
At 128 clients in the first run, all 169 requests taking over 700 ms began
within a 2.1-second interval. This variability makes tail latency an important
limit for this deployment.

[Repeat JSON](standalone-repeat.json) · [Extended curve](standalone-repeat.svg)

### Elasticsearch pause experiment

On this host with 192 logical CPUs, Elasticsearch used a 2 GiB heap and
reported 123 parallel GC workers at startup. We restarted only Elasticsearch
with the same data and heap, adding `-XX:ParallelGCThreads=8` and
`-XX:ConcGCThreads=2` to `ES_JAVA_OPTS`. We replayed the original fixed sweep
twice. Each cell shows the first experiment followed by its repeat. Pause
times are the longest JVM pauses ending inside each timed window.

| Clients | ES pause (ms) | Valid QPS | Valid / 8,000 | P99 (ms) |
|---:|---:|---:|---:|---:|
| 16 | 8.94 → 6.57 | 303.61 → 323.73 | 7,855 → 7,874 | 235.13 → 311.13 |
| 24 | 4.73 → 4.59 | 399.09 → 392.44 | 7,995 → 7,970 | 92.96 → 98.95 |
| 32 | 6.91 → 6.39 | 394.42 → 416.68 | 7,921 → 7,992 | 262.07 → 114.93 |
| 64 | 125.83 → 4.95 | 388.09 → 410.67 | 7,920 → 7,986 | 585.62 → 255.92 |
| 128 | 5.96 → 61.64 | 381.33 → 414.48 | 7,873 → 7,992 | 1307.26 → 371.10 |

At 24 clients, both experiments passed 99% valid and exceeded 390 valid QPS.
Both missed the threshold at 16 clients. The first had 145 failures even
though its longest recorded GC pause was under 9 ms. Shorter Elasticsearch
pauses alone did not guarantee a passing valid rate.

Restarting Elasticsearch changed its caches and the Standalone exposure history
continued to grow. These runs cannot isolate a GC effect. The platform defaults
remain unchanged. We excluded these runs from the version comparison.

[Experiment](standalone-gc.json) · [Repeat](standalone-gc-repeat.json) · [Pause summaries](standalone-es-pauses.json)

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

![Cluster throughput and P99 by version at identical client counts](../cluster-comparison.svg)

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

[Probe](../cluster.json) · [Discovery curve](../cluster.svg) · [Confirmation](../cluster-confirm.json)
· [v0.2.1 confirmation](../../v0.2.1/cluster-confirm.json)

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

[Repeat JSON](../cluster-repeat.json) · [Extended curve](../cluster-repeat.svg) · [Container CPU](../cluster-repeat-cpu.json)

## What changed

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
- In the first optimized Standalone sweep, the server used 32 blocking API
  threads. At 32 clients, 288 of 8,000 requests
  failed and the graph logged 282 merge timeouts. The final Compose default is
  20 blocking API threads, with the existing 256-entry queue. Client timings
  include queueing. See the [32-thread probe](standalone-32-workers.json) and
  [32-thread confirmation](standalone-32-workers-confirm.json).

These results reflect all the changes together. In a separate correctness check we kept the same live
Cluster indexes, input data and model while swapping the service code. For the
first 40 users in the ordered workload, all 480 returned entries matched exactly,
including order, channel contributions, recall scores, rank scores and final scores.
Relevance on other workloads requires separate evaluation.

## Before optimization

The v0.2.2 development baseline at `1f331ff` still pinned rec-server `d61cd31`
and rank-engine `e33f3cb`. We probed both modes, then ran one 8,000-request
confirmation at each v0.2.1 reference load. Those single-level runs started
their own user cursor. We used them to check the historical baseline on the
new deployment. The comparisons above use the matching full sweeps from
[v0.2.1](../../v0.2.1/README.md). Some initial probe levels overlapped build
work on this host. The old rank-engine differed from v0.2.1 only in its
README and Compose model path. The rec-server revision was identical.

| Mode | Clients | Valid QPS | Valid / attempts | P99 | Evidence |
|---|---:|---:|---:|---:|---|
| Standalone | 24 | 260.15 | 7,949 / 8,000 | 135.32 ms | [Probe](standalone-before.json) · [Confirmation](standalone-before-confirm.json) |
| Cluster | 16 | 130.31 | 7,982 / 8,000 | 226.48 ms | [Probe](../cluster-before.json) · [Confirmation](../cluster-before-confirm.json) |

## Scope and reproduction

Measured on 2026-12-27 on the shared Linux host used for v0.2.1, with two Intel
Xeon Platinum 8469C CPUs, 96 physical cores, 192 logical CPUs and 1,007 GiB RAM.
The client used Python 3.13.13 over loopback HTTP/1.1. Rec-server ran on Temurin
21.0.11. We used the same 10,000 users, 10,000 items, 143,488 events, build 19
model bundle and catalog 18. The summaries record input hashes and
the rec-server revision. The final Cluster summaries also record rank-engine
`7e26e6f`. Both modes used rec-server `59df790` for the final comparison.

The local test deployment used isolated Docker networks, names, storage and
loopback ports. It ran the online services from the pinned sources with reused
image dependencies, Redis and Elasticsearch. Cluster also ran rank-engine and
the Airflow API with its database for console health checks. Elasticsearch
disk thresholds were adjusted for the shared filesystem. This measures the
online request path with imported sample data. It excludes concurrent streaming,
training, scheduled jobs and the rest of the platform. The earlier baseline used
the full deployment scripts. Background load and service topology can affect
latency. Repeat the tests on your own deployment before sizing capacity.

The [item-v1 protocol](../../../README.md) uses 3,401 eligible users and requests
12 items. Each probe level had 100 warmups and 1,000 timed requests. Confirmation
used 250 warmups and 8,000 timed requests per level. Each final probe started with
fresh storage. The fixed sweep followed discovery on the same deployment without
resetting caches or Standalone exposures. Previously recorded exposures
and one-off host stalls can affect an individual level. Each point represents
one measurement, without a confidence interval.

For the Cluster repeat and Standalone confirmation we read each container’s
Linux `cpuacct.usage` counter once per second. We divided the CPU time between
the first and last samples inside the timed request window by the elapsed time.
100% equals one logical CPU. Health checks and other container activity can
contribute. These observations help identify where to profile next.

Run the following on separate, fresh sample deployments from the distribution root.
Use `./standalone/start.sh` or `./cluster/start.sh` to include all platform services.
For this historical Standalone run, use the [comparison commands](../../../README.md#compare-versions)
with the candidate path under `results/v0.2.2/initial/` and rec-server `59df790`.

```bash
# Standalone
./benchmark/run.sh standalone
./benchmark/run.sh standalone --fixed --concurrency 16 24 32 64 128 --warmup 250 --requests 8000
./benchmark/run.sh standalone --fixed --concurrency 16 24 32 64 128 256 --warmup 250 --requests 8000

# Cluster
./benchmark/run.sh cluster
./benchmark/run.sh cluster --fixed --concurrency 8 12 16 20 24 28 32 --warmup 250 --requests 8000
./benchmark/run.sh cluster --fixed --concurrency 8 12 16 20 24 28 32 64 128 256 --warmup 250 --requests 8000
```

The first Cluster sweep appends 32 clients to the v0.2.1 schedule. Each mode’s
repeat starts a fresh user cursor on its warmed deployment and extends to
256 clients. A fixed sweep exits with code 1 if any level misses the valid-rate
threshold. The driver still writes all results, including failures and missing ranks.
