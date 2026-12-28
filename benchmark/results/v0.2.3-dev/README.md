# OpenRec v0.2.3-dev · serving performance

**The clearest gain was reliability.** At the Compose default of 20 blocking
threads, both development sweeps returned all 12 items in every timed request.
The Cluster sweep also returned all required ranking scores. The graph counters
showed no failed, timed-out or cancelled nodes in those two sweeps.
Under [live writes, training and model switches](cluster-endurance/README.md)
the first hour had 79 incomplete or failed requests. A second hour with
logging fixes, optional startup GC freezing and different background load
had two lists without ranks in 577,250 attempts. Worst-window P99 rose from 139.3 to
165.3 ms. Both hours and these sweeps predate the New board refactor.
The [later board checks](cluster-endurance/README.md#board-refactor-verification)
found four rank timeouts during publication. A five-minute repeat with
an optional 1 ms Python thread switch interval passed 57,454 requests.
The new build still needs a full endurance run.

| Mode and blocking threads | v0.2.2 invalid / 56,000 | Development invalid / 56,000 | Development result |
|---|---:|---:|---|
| Standalone · 20 | 205 | 0 | Throughput within 1.3% of the previous version at 8–64 clients |
| Cluster · 20 | 155 | 0 | At 16 clients, valid QPS rose 3.9% and P99 fell from 103.69 to 94.27 ms |
| Standalone · 32 | 1,327 | 0 | The 256-client run included a burst of long responses |
| Cluster · 32 | 1,444 | 18 | All 18 invalid responses lacked ranks |

These comparisons use 448,000 timed attempts across eight fixed sweeps.
Read the arrows **within each mode**. Standalone includes synthetic exposures.
Cluster runs a CPU ranking service and combines its predictions with recall
scores. Its richer request path and stricter checks affect throughput. Streaming,
training and model management also use resources in a live Cluster.

For this machine, **start around 16–24 clients** at the default thread count.
From 24 through 256 clients, development Standalone throughput stayed near
310 valid requests/s and Cluster stayed near 270. Increasing concurrency
raised P99 from 114 to 879 ms and from 141 to 1,068 ms respectively. The
plateau is a practical saturation signal for this setup. A higher peak at
a single level does not establish a production capacity limit.

## Compose thread count · 20

Each version used a fresh deployment. The first 200 preheat requests on the
development Cluster included six HTTP 500 responses and one empty response.
The next 2,000 passed. The 700 per-level warmups in each development sweep
also passed. [All warmup counts](throughput/warmups.json) are separate from
timed outcomes. Open circles in the charts indicate a valid rate below 99%.

### Standalone · 0.2.2 → 0.2.3-dev

Matched 7 levels at 8,000 requests each. Δ QPS requires both valid rates to reach 99.00%.

| Clients | Valid QPS | Δ QPS | Valid rate | P95 (ms) | P99 (ms) |
|---:|---:|---:|---:|---:|---:|
| 8 | 203.42 → 200.82 | -1.3% | 100.000% → 100.000% | 46.47 → 47.53 | 50.66 → 52.02 |
| 16 | 295.21 → 297.75 | +0.9% | 99.925% → 100.000% | 69.69 → 69.07 | 78.13 → 76.91 |
| 24 | 312.06 → 308.03 | -1.3% | 99.787% → 100.000% | 99.71 → 101.13 | 111.87 → 114.36 |
| 32 | 312.66 → 308.78 | -1.2% | 99.725% → 100.000% | 130.47 → 133.59 | 146.37 → 147.94 |
| 64 | 312.49 → 310.20 | -0.7% | 99.787% → 100.000% | 230.76 → 233.18 | 243.66 → 247.73 |
| 128 | 309.51 → 311.37 | — | 98.463% → 100.000% | 435.51 → 438.11 | 450.24 → 450.70 |
| 256 | 312.83 → 310.44 | -0.8% | 99.750% → 100.000% | 855.35 → 858.40 | 1009.81 → 878.69 |

![Standalone throughput and P99 with 20 blocking threads](throughput/standalone-20.svg)

[v0.2.2 measurements](throughput/standalone-20-v0.2.2.json) · [Development measurements](throughput/standalone-20-dev.json)

### Cluster · 0.2.2 → 0.2.3-dev

Matched 7 levels at 8,000 requests each. Δ QPS requires both valid rates to reach 99.00%.

| Clients | Valid QPS | Δ QPS | Valid rate | P95 (ms) | P99 (ms) |
|---:|---:|---:|---:|---:|---:|
| 8 | 162.01 → 166.55 | +2.8% | 99.888% → 100.000% | 63.14 → 60.56 | 69.60 → 66.16 |
| 16 | 245.91 → 255.58 | +3.9% | 99.963% → 100.000% | 89.42 → 83.19 | 103.69 → 94.27 |
| 24 | 259.18 → 269.77 | +4.1% | 99.800% → 100.000% | 123.41 → 116.77 | 150.74 → 141.47 |
| 32 | 263.34 → 270.15 | +2.6% | 99.850% → 100.000% | 158.84 → 154.79 | 198.62 → 191.14 |
| 64 | 261.49 → 268.98 | +2.9% | 99.287% → 100.000% | 287.98 → 280.46 | 356.32 → 361.58 |
| 128 | 259.32 → 271.95 | +4.9% | 99.713% → 100.000% | 554.27 → 507.71 | 656.22 → 577.18 |
| 256 | 251.07 → 270.44 | +7.7% | 99.562% → 100.000% | 1131.34 → 1033.69 | 2733.15 → 1067.56 |

![Cluster throughput and P99 with 20 blocking threads](throughput/cluster-20.svg)

[v0.2.2 measurements](throughput/cluster-20-v0.2.2.json) · [Development measurements](throughput/cluster-20-dev.json)

## Direct JVM thread count · 32

The larger pool admitted more simultaneous graph work. At 16 clients,
valid QPS improved 6.3% for Standalone and 5.1% for Cluster across versions.
At 32 clients the older builds no longer met the 99% criterion. Percentages
are withheld wherever either version falls below that threshold.

One Standalone user-feature timeout and one rank-node failure occurred
despite every response passing the Standalone checks. Cluster recorded 16
rank timeouts and two rank failures, plus two user-feature timeouts and one
new-items timeout. Multiple node events can belong to the same request.

### Standalone · 0.2.2 → 0.2.3-dev

Matched 7 levels at 8,000 requests each. Δ QPS requires both valid rates to reach 99.00%.

| Clients | Valid QPS | Δ QPS | Valid rate | P95 (ms) | P99 (ms) |
|---:|---:|---:|---:|---:|---:|
| 8 | 192.70 → 204.02 | +5.9% | 100.000% → 100.000% | 53.50 → 47.42 | 66.79 → 53.20 |
| 16 | 282.38 → 300.18 | +6.3% | 99.588% → 100.000% | 75.97 → 69.24 | 86.74 → 76.49 |
| 24 | 301.69 → 321.71 | — | 98.263% → 100.000% | 108.93 → 97.71 | 129.85 → 108.73 |
| 32 | 306.90 → 331.43 | — | 95.562% → 100.000% | 135.01 → 126.40 | 159.42 → 140.50 |
| 64 | 309.66 → 325.23 | — | 96.425% → 100.000% | 235.87 → 229.93 | 255.24 → 248.91 |
| 128 | 316.58 → 323.99 | — | 97.338% → 100.000% | 440.29 → 433.25 | 463.69 → 451.68 |
| 256 | 310.48 → 331.90 | — | 96.237% → 100.000% | 855.83 → 815.16 | 893.28 → 3028.05 |

![Standalone throughput and P99 with 32 blocking threads](throughput/standalone-32.svg)

[v0.2.2 measurements](throughput/standalone-32-v0.2.2.json) · [Development measurements](throughput/standalone-32-dev.json)

### Cluster · 0.2.2 → 0.2.3-dev

Matched 7 levels at 8,000 requests each. Δ QPS requires both valid rates to reach 99.00%.

| Clients | Valid QPS | Δ QPS | Valid rate | P95 (ms) | P99 (ms) |
|---:|---:|---:|---:|---:|---:|
| 8 | 160.16 → 168.92 | +5.5% | 99.925% → 99.800% | 63.65 → 59.29 | 69.06 → 66.86 |
| 16 | 247.29 → 259.81 | +5.1% | 99.912% → 100.000% | 87.29 → 82.79 | 100.97 → 96.47 |
| 24 | 268.58 → 279.01 | +3.9% | 99.188% → 100.000% | 124.84 → 120.55 | 153.10 → 148.28 |
| 32 | 269.85 → 288.46 | — | 95.050% → 99.987% | 165.36 → 158.39 | 208.98 → 195.46 |
| 64 | 275.34 → 287.58 | — | 96.138% → 99.987% | 283.97 → 283.72 | 343.86 → 346.29 |
| 128 | 274.01 → 288.48 | — | 95.662% → 100.000% | 505.61 → 517.46 | 556.79 → 601.79 |
| 256 | 272.20 → 289.16 | — | 96.075% → 100.000% | 1015.56 → 1005.31 | 3305.42 → 1049.27 |

![Cluster throughput and P99 with 32 blocking threads](throughput/cluster-32.svg)

[v0.2.2 measurements](throughput/cluster-32-v0.2.2.json) · [Development measurements](throughput/cluster-32-dev.json)

## Standalone at 256 clients

For the 32-thread development sweep, 106 requests took over two seconds.
All began in the first 36 ms of the timed level. No other request at that level
exceeded two seconds. The 100 warmup requests could not cover all 256 client
connections, so we repeated the load on a fresh development deployment with
the same 32 threads. After the 2,200-request preheat at eight clients, each
test below opened a fresh client pool and issued 8,000 timed requests.

| In order | Warmup | Valid / 8,000 | Valid QPS | P99 ms |
|---|---:|---:|---:|---:|
| 1 | 100 | 7,903 | 299.87 | 1,173.88 |
| 2 | 1,024 | 8,000 | 321.15 | 848.05 |
| 3 | 1,024 | 8,000 | 323.24 | 844.33 |
| 4 | 100 | 8,000 | 323.51 | 840.59 |

The first repeat returned 97 HTTP 500 errors and had timeouts across several
nodes, including blacklist and merge. The last repeat used the original warmup
length and passed. None reproduced the two-second burst. With 20 threads the
development P99 was 878.69 ms in the sweep and 866.54 ms with a 1,024-request
warmup afterwards. These results leave the cause of the initial spike open.
Prefer a gradual increase in traffic and check cold-path failures independently.
The [256-client measurements](throughput/standalone-256.json) include warmup
outcomes, node counters and the timing of requests above two seconds.


## Method and limits

- The source baseline used the v0.2.2 tags for OpenRec, rec-server, SDK,
  rec-algorithm, rank-engine and rec-console. The candidate used the local
  v0.2.3-dev working trees. The JSON refs identify the distribution manifests.
  The local candidate includes uncommitted changes. Its serving JAR includes
  the Elasticsearch lifecycle fix and the packaged item DAG budget changes.
  The later event alias and logging fixes were tested separately.
- Both versions used the same current [item-v1 driver](../../load/driver.py), identical
  fixture hashes, 3,401 eligible users in the same sequence, and their own
  validated default artifacts and packaged graphs. [Input fingerprints](throughput/inputs.json)
  include the LR weights, recall tables, graph and JAR. This compares whole
  deployments. Version changes in ranking inputs, recall and node budgets
  prevent attributing a difference to any single optimization.
- Both versions used separate single-host Docker networks, Elasticsearch 8.5,
  Redis 7.2, Java 21 with a 1–3 GiB heap and a 40 ms GC target, and the real
  rec-console health check. Cluster added one CPU LR worker, a 300-second full
  refresh interval and a Kafka broker. The development worker polled feature
  deltas once per second. No events, training or model switches targeted these
  serving stacks during the sweeps. Python GC used runtime defaults.
- The shared Linux host exposed two NUMA nodes and 192 logical CPUs. Online
  services shared CPUs 32–47. The client used 88–91. Other tests, including
  the independent endurance deployment, ran on the host. Some background
  jobs also used CPUs 40–47. Do not combine these numbers with the
  [earlier v0.2.2 report](../v0.2.2/README.md) from a different setup.
- At 32 threads the run order was baseline then candidate for Standalone
  and candidate then baseline for Cluster. At 20 threads the order within
  each mode was reversed. Each combination has one full sweep. Differences
  of a few percent may reflect scheduling and background load.
- The client used a five-second socket timeout and measured wall time through
  response receipt. Latency includes failures. The one-second graph budget
  starts after admission, so a queued request can take longer end to end.

For each fresh deployment set `SERVER_BLOCKING_THREADS` before launch, then run
the commands below with `MODE=standalone` or `MODE=cluster`. Use the matching
distribution manifest with the same driver for both versions. Keep the full
JSON even if the fixed-sweep command exits nonzero on an overloaded level.

```bash
./benchmark/run.sh "$MODE" --fixed --concurrency 8 --warmup 200 --requests 2000
./benchmark/run.sh "$MODE" --fixed --concurrency 8 16 24 32 64 128 256 \
  --warmup 100 --requests 8000
```

See the [live refresh study](cluster-refresh/README.md), [CPU placement trials](cluster-placement/README.md)
and [million-item feature experiment](feature-refresh/README.md) for component-level measurements.
