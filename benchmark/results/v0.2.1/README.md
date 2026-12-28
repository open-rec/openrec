# OpenRec v0.2.1 item recommendation benchmark

**Standalone reached a plateau near 260 valid requests/s.** The best confirmation level was
24 clients with 265.52 valid requests/s. At 128 clients, throughput was slightly lower and
P99 had risen from 112.14 to 981.01 ms.

**Cluster reached 129.30 valid requests/s at 16 clients** with 99.775% valid responses.
At 20 clients, throughput edged up to 130.78 valid requests/s but only 97.86% were valid.
At 32 clients, the short probe still got HTTP 200 for every request. Only 96 of 1,000
responses included complete ranking scores.

These are measured operating points on a shared host. Use them to compare future runs of the
same mode. Standalone skips model scoring and cluster uses a single CPU ranking worker.
Neither a latency objective nor a production capacity guarantee is implied.

## How to read the results

- The automatic probe used 100 warmup and 1,000 measured requests per level. The follow-up
  used 250 warmup and 8,000 measured requests per level around the observed limit.
  Across both modes that gives 101,000 timed requests and 4,050 warmups.
- QPS includes failures. Valid QPS counts successful recommendations under the
  [item-v1 protocol](../../README.md#workload-and-measurement). All valid lists here had
  12 items. The cluster check requires a finite rank score on every item. Latencies
  include failed attempts. Hollow points on the probe charts fall below 99% valid.
- The headline for each mode uses the highest **valid QPS** from the longer runs that
  met the 99% threshold. Each level was measured once per sweep. Intermediate levels
  and run-to-run variation can change the best observed point.

## Standalone

![Standalone valid QPS levels off while P99 rises](standalone.svg)

### Automatic probe

| Clients | QPS | Valid QPS | Valid | HTTP 500 | P50 ms | P95 ms | P99 ms |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 20.93 | 20.72 | 990 | 10 | 42.58 | 54.29 | 228.67 |
| 2 | 45.91 | 45.87 | 999 | 1 | 43.14 | 48.58 | 53.13 |
| 4 | 89.90 | 89.90 | 1,000 | 0 | 42.86 | 53.22 | 59.69 |
| 8 | 164.61 | 164.61 | 1,000 | 0 | 46.89 | 57.78 | 72.64 |
| 16 | 260.10 | 260.10 | 1,000 | 0 | 60.27 | 70.95 | 88.58 |
| 32 | 262.52 | 262.52 | 1,000 | 0 | 120.32 | 133.66 | 140.35 |
| 64 | 260.17 | 258.09 | 992 | 8 | 241.18 | 270.19 | 283.25 |

The driver stopped at 64 clients after two levels with little throughput gain over
16 clients and higher P95. The first level included 10 HTTP 500 responses. The graph counters
showed timeouts across multiple recall nodes in that window.

### Confirmation

| Clients | QPS | Valid QPS | Valid | HTTP 500 | P50 ms | P95 ms | P99 ms |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 16 | 256.11 | 254.96 | 7,964 | 36 | 59.97 | 73.57 | 95.75 |
| 24 | 265.59 | 265.52 | 7,998 | 2 | 89.72 | 103.26 | 112.14 |
| 32 | 262.45 | 260.94 | 7,954 | 46 | 119.56 | 134.25 | 169.87 |
| 64 | 257.38 | 253.77 | 7,888 | 112 | 240.94 | 271.68 | 489.78 |
| 128 | 261.97 | 259.88 | 7,936 | 64 | 478.71 | 500.50 | 981.01 |

The longer sweep extended the range through 128 clients. The HTTP 500 rate varied across
levels and exceeded 1% at 64 clients. Increasing concurrency above 24 did not improve valid
throughput in this sweep.

[Probe JSON](standalone.json) · [Confirmation JSON](standalone-confirm.json)

## Cluster

![Cluster valid QPS drops sharply at 32 clients as ranking times out](cluster.svg)

### Automatic probe

| Clients | QPS | Valid QPS | Valid | HTTP 500 | Missing rank | P50 ms | P95 ms | P99 ms |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 17.45 | 17.36 | 995 | 5 | 0 | 53.29 | 63.08 | 90.10 |
| 2 | 35.61 | 35.43 | 995 | 1 | 4 | 52.20 | 63.65 | 163.63 |
| 4 | 71.30 | 71.16 | 998 | 2 | 0 | 52.46 | 67.70 | 146.98 |
| 8 | 109.49 | 109.38 | 999 | 1 | 0 | 64.52 | 142.43 | 186.38 |
| 16 | 131.22 | 131.22 | 1,000 | 0 | 0 | 108.39 | 205.07 | 225.72 |
| 32 | 128.62 | 12.35 | 96 | 0 | 904 | 247.01 | 262.24 | 290.95 |

The 32-client probe stopped for overload. Valid throughput dropped to 12.35 requests/s while
total throughput stayed at 128.62 requests/s. The missing scores coincided with 904
`RankNode` timeouts under the default 200 ms node budget.

### Confirmation

| Clients | QPS | Valid QPS | Valid | HTTP 500 | Missing rank | P50 ms | P95 ms | P99 ms |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 8 | 115.22 | 115.18 | 7,997 | 3 | 0 | 61.86 | 133.30 | 165.35 |
| 12 | 123.87 | 123.23 | 7,959 | 3 | 38 | 82.57 | 185.43 | 217.04 |
| 16 | 129.59 | 129.30 | 7,982 | 7 | 11 | 109.79 | 210.56 | 231.99 |
| 20 | 133.64 | 130.78 | 7,829 | 5 | 166 | 130.51 | 241.70 | 261.62 |
| 24 | 135.80 | 124.14 | 7,313 | 2 | 685 | 159.84 | 253.99 | 266.59 |
| 28 | 128.09 | 75.38 | 4,708 | 23 | 3,269 | 235.32 | 261.95 | 294.78 |

The confirmation sweep narrowed the drop below 99% valid to the interval between 16 and 20
clients. At 28 clients the server recorded 3,271 `RankNode` timeouts, while the client
counted 3,269 responses with missing scores and 23 HTTP 500 errors. Server counters describe
node events. Only client outcomes are mutually exclusive.

During this sweep, rank-engine used about 93% of one logical CPU at 16 clients and 100% at 24.
These estimates use one-second samples of process CPU time inside the measured windows.
Investigate ranking capacity first when tuning this deployment. These counters alone cannot
isolate the cost of inference from queueing or other work in the ranking service.

[Probe JSON](cluster.json) · [Confirmation JSON](cluster-confirm.json)

## Environment and reproduction

- Measured on 2026-12-26 with the v0.2.1 distribution at
  `755a7f535e401b7546f16697f304dc8b95d89816`, matching component releases and the optional
  model bundle (build 19, catalog 18). The cluster served the default LR model on CPU.
  The JSON files record the rec-server revision and fixture checksums.
- Shared Linux x86-64 host, two Intel Xeon Platinum 8469C CPUs, 96 physical cores,
  192 logical CPUs and 1,007 GiB RAM. Temurin 21.0.11 and Python 3.13.13. The closed-loop
  client used HTTP/1.1 over loopback. Each mode ran separately with isolated Docker names,
  networks and storage. Other workloads shared the host.
- The runs reused local images, remapped host ports and adjusted Elasticsearch disk
  watermarks for the test filesystem. The request deadline was 1,000 ms with the original
  graph timeouts. Server graph execution counts matched the measured attempts at every level.
  Driver CPU usage stayed below 7% of one logical CPU.
- The sample contains 10,000 users, 10,000 items and 143,488 events. Each invocation cycled
  through the same ordered pool of 3,401 users. Confirmation followed discovery on the same
  deployment without clearing caches or standalone exposures.

To repeat the tests, unpack the matching v0.2.1 source and model bundles in a clean workspace
for each mode. Copy `benchmark/run.sh`, `benchmark/__init__.py`, `benchmark/load/`,
`benchmark/reporting/` and `scripts/lib/item_api.py` from this checkout, keeping the same paths
relative to the v0.2.1 distribution root. The defaults below
use the standard published ports. For a different mapping, pass both `--server` and `--console`
as shown in the [driver guide](../../README.md#run).

```bash
# In the standalone workspace
./standalone/start.sh
./benchmark/run.sh standalone
./benchmark/run.sh standalone --fixed --concurrency 16 24 32 64 128 --warmup 250 --requests 8000
```

```bash
# In the cluster workspace
./cluster/start.sh
./benchmark/run.sh cluster
./benchmark/run.sh cluster --fixed --concurrency 8 12 16 20 24 28 --warmup 250 --requests 8000
```

Both fixed sweeps deliberately included loads beyond the 99% threshold and returned exit
code 1 with complete reports. The JSON files retain warmup counts, error categories, elapsed
times, client utilization and server counter deltas. Node failures can overlap within one request.
