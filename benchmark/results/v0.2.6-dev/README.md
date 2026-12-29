# v0.2.6 development measurements

Local application availability study on 2026-12-29. [Measurements](measurements.json)
include all 12 sweeps in start order, the two complete mixed traffic windows and the
fault injection report counters. See [acceptance details](../../../docs/reliability-acceptance.md)
for the failure scenarios and recovery checks.

## Compare releases within each mode

Each cell is the median of three independent sweeps at that concurrency. P99 is the
median of the three per-run P99 values. The change column compares valid QPS against
v0.2.5. All 57,600 measured requests returned 12 unique results, with the expected
ranking behavior and no recorded graph failures. Each run also completed all warmups.

## Standalone

| Clients | v0.2.5 QPS | v0.2.6-dev QPS | Change | v0.2.5 P99 ms | v0.2.6-dev P99 ms |
|---:|---:|---:|---:|---:|---:|
| 1 | 29.63 | 28.89 | -2.50% | 42.59 | 40.81 |
| 8 | 184.85 | 186.89 | +1.10% | 63.82 | 63.18 |
| 20 | 216.74 | 212.64 | -1.89% | 127.14 | 132.95 |
| 32 | 218.20 | 211.56 | -3.04% | 189.01 | 190.66 |

## Cluster

| Clients | v0.2.5 QPS | v0.2.6-dev QPS | Change | v0.2.5 P99 ms | v0.2.6-dev P99 ms |
|---:|---:|---:|---:|---:|---:|
| 1 | 25.49 | 25.52 | +0.12% | 49.30 | 46.79 |
| 8 | 179.27 | 175.85 | -1.91% | 64.14 | 64.52 |
| 20 | 205.83 | 202.59 | -1.57% | 179.47 | 144.35 |
| 32 | 202.80 | 203.58 | +0.38% | 215.60 | 207.02 |

The largest median throughput drop was 3.04% for Standalone at 32 clients.
Cluster throughput at that point was nearly unchanged. The high-concurrency Cluster
P99 varied across runs. A single local host and three trials cannot establish a
statistically reliable speedup or a production latency bound. The fixed points cover
the observed throughput plateau. They do not establish maximum capacity.

## Method

* One Linux x86-64 host with 192 logical CPUs. CPU affinity was 58–63 for the
  generator, 64–79 for rec-server, 80–87 for the CPU LR ranker, 88–93 for
  Elasticsearch and 94–95 for Redis. Each service had one instance. Only one
  version at a time received benchmark requests. A separate HA exercise and
  builds shared the host, so these are indicative measurements.
* Load each version into its own isolated serving environment with the same
  bundled fixture and bootstrap models. Run the item driver from the corresponding
  source tree. The release baseline used v0.2.5. The candidate used the local
  development worktree. The first baseline Standalone invocation failed during
  driver import before any traffic and was rerun last. The JSON records actual order.
* The fixed workload requests the default graph and uses 3,401 eligible users.
  Standalone bypasses remote ranking. Cluster reads Redis features and scores
  with rank-engine. No batch jobs or stream mutations targeted these four serving
  environments. Replicated traffic and A/B delivery were tested separately.
* Run the following once per trial, setting MODE, SERVER and CONSOLE to the
  deployment under test and OUTPUT to an unused directory.

```bash
python3 -m benchmark.load.driver "$MODE" --server "$SERVER" --console "$CONSOLE" \
  --fixed --concurrency 1 8 20 32 --requests 1200 --warmup 240 --timeout 6 --output "$OUTPUT"
```
