# OpenRec recommendation benchmark

Measure a running **standalone** or **cluster** deployment using the bundled sample data.
The driver increases concurrency to find where adding clients stops improving valid throughput.
It only needs Python 3.9+ and Bash. See the
[v0.2.2 development measurements](results/v0.2.2/README.md) and the
[v0.2.1 baseline](results/v0.2.1/README.md).

Compare **versions within a mode**. Standalone runs retrieval, filtering and list rules
and records synthetic exposures. Cluster also sends candidates to rank-engine for
online scoring, combines predicted and recall scores and accepts real client feedback.
It supports streaming updates, scheduled workflows and model publication. Those background
jobs are outside this API workload. The two modes perform different work and have
different success criteria, so their absolute QPS values do not rank their quality.

## Run

Use an isolated deployment with the default graph, a fresh fixture and no other load generators.
The benchmark sends real recommendations. **Standalone records synthetic exposures** as it normally
does, so later requests can see different candidates. Cluster leaves exposure reporting to clients.
The driver never starts or stops services, changes deadlines, deletes exposures or resets storage.

From the distribution root, run the command matching the active deployment.

```bash
# After ./standalone/start.sh
./benchmark/run.sh standalone

# In a separate cluster environment, after ./cluster/start.sh
./benchmark/run.sh cluster
```

By default the driver checks rec-console on port 8095 and rec-server on port 13579.
It checks the console's mode and rec-server's readiness for `item:default` before sending load.
Point both origins at the same deployment if you map different host ports.

```bash
./benchmark/run.sh cluster --server http://127.0.0.1:43579 --console http://127.0.0.1:48095

# Recheck a suspected throughput plateau with longer, fixed runs.
./benchmark/run.sh standalone --fixed --concurrency 16 24 32 64 128 --warmup 250 --requests 8000

# Choose the initial steps and bound the automatic search.
./benchmark/run.sh cluster --concurrency 1 4 8 --max-concurrency 64 --min-valid-rate 0.99
```

## Set a latency budget

To find the highest valid QPS that also meets an application latency budget, add
`--max-p99-ms`. For example, to require at least 99.9% valid responses and P99 at
most 150 ms in a Standalone fixed sweep, use the following command.

```bash
./benchmark/run.sh standalone --fixed --concurrency 16 24 32 64 \
  --requests 8000 --min-valid-rate 0.999 --max-p99-ms 150
```

The budget is inclusive. It affects qualification, exit status and comparison charts.
Discovery continues beyond a missed latency budget to locate the throughput plateau.
Omit the flag for the original validity-only rule. Both versions must use identical
budgets. Reports from v0.2.2 and earlier have no latency budget.

## Compare versions

Run the same fixed confirmation steps on each version after discovery, starting with
fresh deployments. Keep the graph, model, input data, hardware, client placement and
background load comparable. From the distribution root, reproduce the published comparisons
with the following commands.

```bash
for mode in standalone cluster; do
  python3 benchmark/compare.py \
    "benchmark/results/v0.2.1/$mode-confirm.json" \
    "benchmark/results/v0.2.2/$mode-confirm.json" \
    --svg "/tmp/$mode-comparison.svg"
done

# Compare the two Standalone builds from the same development version.
python3 benchmark/compare.py benchmark/results/v0.2.2/initial/standalone-confirm.json \
  benchmark/results/v0.2.2/standalone-confirm.json --svg /tmp/standalone-stability.svg
```

The command compares matching client counts in order. It labels different builds
of the same version with their rec-server revisions. Appending a higher load is fine.
Inserting a step changes the user cursor for subsequent levels. A dash withholds a percentage
when either run misses the valid-rate threshold or the baseline throughput is zero.
Inspect both latency percentiles and the raw failure counts even when throughput improves.
The comparison checks the recorded protocol and fixture. It cannot verify deployed revisions
or hardware.

## Reading the curve

Discovery starts at 1, 2, 4, 8 and 16 clients, then doubles to a maximum of 256.
The ceiling is also capped at the number of timed requests per level. Each level gets 100 warmup
requests followed by 1,000 timed requests. Counts are totals across all clients at that level.
The driver checks for these conditions after each level.

| Stop condition | Interpretation |
|---|---|
| `plateau` | Two consecutive higher loads both reach at most 105% of the earlier best valid QPS, while both P95s rise to at least 125% of that earlier level's P95. |
| `overload` | At least 20% of requests are invalid. Inspect the errors, then test intermediate client counts to narrow the boundary. |
| `driver_cpu_limit` | Driver process CPU time reaches 85% of one core. The load generator may be limiting the measurement. |
| `transport_limit` | At least 20% of attempts have a non-timeout transport error. Check connectivity and client resources. |
| `concurrency_limit` | The ceiling was reached without another signal. The service limit remains unknown. |
| `fixed_complete` | All requested levels ran with `--fixed`. Automatic stopping is disabled. |

The report separates the highest observed valid QPS from the best level with at least 99% valid
responses. Change the latter with `--min-valid-rate`. Pick an operating point using your latency
budget too. A short, closed-loop run cannot establish sustained production capacity. Repeat the
levels around the bend with more requests and inspect P99, failures and server metrics.

## Workload and measurement

- `item-v1` posts to `/api/recommend` with scene `scene_0`, experiment `default`, query `item`,
  type `click`, 12 requested results and debug disabled. Standalone bypasses model scoring.
  Cluster calls rank-engine. Compare versions within the same mode.
- The driver cycles through 3,401 distinct users with a click in that scene in `data/test/event.csv`,
  ordered by SHA-256 of the user ID. It excludes startup user `user_0`. The cursor advances through
  both warmup and measured requests across levels and restarts on a new invocation.
- Each client has one persistent HTTP connection and at most one outstanding request.
  The next request follows the previous response without a delay. No retries. The default socket
  timeout is five seconds. Payloads are prepared before timing.
- **QPS** counts all attempts divided by wall time from the first request start to the last
  response read or error. **Valid QPS** uses the same interval and counts only valid responses.
  Valid responses have HTTP 200, code 200, true status, 1–12 unique item IDs and finite scores.
  Cluster requires a finite `rankScore` for every result, including zero. Missing ranks count as
  `rank_missing`. Standalone expects absent or null ranks. A short valid list counts toward valid
  QPS. The `full_lists` counter separately reports valid lists of 12.
- Latency covers request transmission through the last response byte or failure, with nearest-rank
  P50, P95 and P99 across **all** measured attempts. JSON validation follows timing. Warmup is excluded.
  `mean_in_flight` is the sum of measured latencies divided by elapsed time.
- The driver samples rec-server's Prometheus counters around each timed window when available.
  Node timeouts, failures and cancellations can overlap within a request. Other traffic can
  contaminate counter differences. Missing counters or a detected reset produce `null`.

## Results and CI

Each run creates a unique directory under `benchmark/.runtime/` or a new `--output` path.
It writes `report.md`, `curve.svg`, `summary.json` and `samples.csv` after each level. CSV timestamps are
monotonic nanoseconds. The version, rec-server ref, cluster rank-engine ref and fixture hashes describe the
driver's local distribution. Verify the deployed services match before publishing results.
Record hardware, model bundle, graph settings, warmup and data state alongside reviewed summaries.

The same before/after scrapes supply `rec_server` metrics in each measured level.
CPU seconds cover the Java process across all cores. Heap values are endpoint samples
in MiB. GC pause counts and times are window deltas. The JSON includes per-node
execution and queue means for the item graph. Nodes can overlap. Counts may differ
from request totals because individual paths can be skipped. Process restarts, missing
series or reset counters can leave fields unavailable. Other traffic and scraping
overhead can affect short windows. These numbers exclude Elasticsearch, Redis and
the separate rank-engine process.

Exit code 0 means at least one level met all selected budgets in discovery, or every level
met them in fixed mode. Exit code 1 means that criterion failed. Exit code 2 indicates a setup or
argument error. Check the stop condition even when the command succeeds.

Quality CI runs `python3 -m unittest discover -s benchmark -v` with a loopback test server.
Run capacity tests separately on an isolated host. The [v0.2.1 baseline](results/v0.2.1/README.md)
shows how to follow a short probe with longer measurements near the limit.
