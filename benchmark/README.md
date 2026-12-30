# OpenRec recommendation benchmark

Measure a running **standalone** or **cluster** deployment using the bundled sample data.
The driver increases concurrency to find where adding clients stops improving valid throughput.
The ordinary driver only needs Python 3.9+ and Bash.
See the [v0.2.6 development comparison](results/v0.2.6-dev/README.md),
[mixed Cluster traffic during publication](../docs/reliability-acceptance.md),
[v0.2.3 candidate measurements](results/v0.2.3/README.md),
[Cluster burst validation](results/v0.2.3/burst/README.md),
[Cluster endurance validation](results/v0.2.3/endurance/README.md),
[earlier v0.2.3 development studies](results/v0.2.3-dev/README.md),
[v0.2.2 development measurements](results/v0.2.2/README.md) and the
[v0.2.1 baseline](results/v0.2.1/README.md).

Compare **versions within a mode**. Standalone runs retrieval, filtering and list rules
and records synthetic exposures. Cluster also sends candidates to rank-engine for
online scoring, combines predicted and recall scores and accepts real client feedback.
It supports streaming updates, scheduled workflows and model publication. Those background
jobs are outside this API workload. The two modes perform different work and have
different success criteria, so their absolute QPS values do not rank their quality.

## Module layout

Use `./benchmark/run.sh standalone` or `./benchmark/run.sh cluster` for a concurrency sweep.
Run the Python helper commands from the distribution root. For example, the former
`python3 benchmark/burst.py` command is now `python3 -m benchmark.load.burst`.

| Directory | Responsibility | Entry point |
| --- | --- | --- |
| [load](load) | Concurrency sweeps and synchronized bursts | `./benchmark/run.sh`, `python3 -m benchmark.load.burst` |
| [reporting](reporting) | Report generation, telemetry, validation and version comparisons | `python3 -m benchmark.reporting.check_sweep`, `python3 -m benchmark.reporting.compare` |
| [cluster](cluster) | Live writes, model switches, endurance and Spark audits | `python3 -m benchmark.cluster.refresh`, `training` and `endurance` in the same package |
| [features](features) | Isolated rank-engine feature update workloads | `./benchmark/run_feature_refresh.sh` |
| [tests](tests) | Protocol, workload and report regression tests | `python3 -m unittest discover -s benchmark/tests -t .` |
| [results](results) | Versioned evidence and reproduction instructions | Keep private runs under `benchmark/.runtime/` |

## Incremental feature refresh

See the [million-item ranking experiment](results/v0.2.3-dev/feature-refresh/README.md)
for the effect of concurrent inserts and deletes on HTTP latency and memory.
Run from the distribution checkout with sibling `rank-engine` and `rec-algorithm`
sources, Docker, a local CPU-compatible ranking image and Redis 7.2.

```bash
./benchmark/run_feature_refresh.sh patch --model fm --size 1000000 --batch 64
./benchmark/run_feature_refresh.sh http 1000000
```

This separate launcher starts a private Redis with no published ports.
The HTTP variant starts a temporary ranking service too. The launcher
removes its containers and data on exit. Each invocation prints JSON.
Use `RANK_IMAGE` and `REDIS_IMAGE` to override the images. For a smoke
test use 10,000 items. Allow several GiB for the million-item run.

## Cluster under live writes

The [Cluster refresh study](results/v0.2.3-dev/cluster-refresh/README.md)
measures recommendation latency while live events pass through Kafka and Spark.
It includes ES New visibility, Redis counts, rank scores, full rebuilds, model
switches and process memory. Use `python3 -m benchmark.cluster.refresh` only on a
**disposable Cluster**. It inserts data and can replace the active item model.
The ordinary `run.sh` benchmark below does neither.

For the [CPU placement and concurrent Spark study](results/v0.2.3-dev/cluster-placement/README.md),
the live driver also supports `--seconds 180 --cycles 6`. Each cycle switches to FM and
back to LR in scheduled mode. With `--pid NAME=PID` the RSS samples contain
elapsed seconds and MiB at ten-second intervals. Run `benchmark/cluster/offline.py`
via Spark to compute analytics and hot recall without publishing an index.

### Hour-long Cluster check

Use the [endurance procedure](results/v0.2.3-dev/cluster-endurance/README.md) for
12 scheduled five-minute windows. Each window uses a fresh scene and readers.
The final count check shares the visibility probe's 60-second drain period.
It records initial and final discrepancies for users and items independently.
Unexpected surplus counts fail immediately.

Use an untouched model probe fixture throughout a series. The default user is
`user_4108` and the default candidates are `item_75`, `item_1` and `item_2`.
Browser exposure tests can change those items' rolling features. A fixed
request time cannot freeze windows rebuilt from live events. The driver
checks Redis for retained time buckets before and after each run. For an
independent series, choose three fixed untouched IDs with `--probe-items`
before measuring. Keep them identical across windows. Keep the original
results when a check fails.

Run `python3 -m benchmark.cluster.endurance "$OUT"/w*.json` to check the full series.
The checker recomputes each window's validations, rejects duplicate scenes and
short or missing runs, and reports the worst window P99. Complete lists per second
uses total measured request time across windows. Setup and drain time are excluded.
Use the Spark audit in the same procedure to verify the persisted login flags,
user and item references and one click per user and item pair. Matching totals
alone can hide a duplicated pair and a missing pair.

## Run

Use an isolated deployment with the default graph, a fresh fixture and no other load generators.
The benchmark sends real recommendations. **Standalone records synthetic exposures** as it normally
does, so later requests can see different candidates. Cluster leaves exposure reporting to clients.
The driver never starts or stops services, changes deadlines, deletes exposures or resets storage.

From the distribution root, run the command matching the active deployment.

```bash
# After ./deploy/start.sh standalone
./benchmark/run.sh standalone

# In a separate cluster environment, after ./deploy/start.sh cluster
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
  python3 -m benchmark.reporting.compare \
    "benchmark/results/v0.2.1/$mode-confirm.json" \
    "benchmark/results/v0.2.2/$mode-confirm.json" \
    --svg "/tmp/$mode-comparison.svg"
done

# Compare the two Standalone builds from the same development version.
python3 -m benchmark.reporting.compare benchmark/results/v0.2.2/initial/standalone-confirm.json \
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

## Burst validation

Use an isolated deployment with no other item traffic and a working Prometheus endpoint.
Run the first command as soon as the server is ready after restarting rec-server.
Each wave releases all clients together. Each client opens a new HTTP connection,
makes one item request and closes it. A fresh process for the second command starts
with different user offsets. Each result includes the spread of client start times
in `launch_ms`, latency, outcomes and graph counter changes.

```bash
python3 -m benchmark.load.burst cluster --clients 100 --waves 8 --idle 0.3 > cold.json
python3 -m benchmark.load.burst cluster --clients 100 --waves 40 --idle 0.25 --offset 40500 > steady.json
```

The driver exits nonzero for a short list, invalid result, incomplete rank scores,
missing or mismatched execution counts, or any graph failure, timeout or cancellation.
The default item series may first appear on the initial business request. A scrape
containing only item warmup executions establishes an initial count of zero.
Keep cold waves separate from the closed-loop capacity curves.

Record whether the driver connects through a Docker published port or directly
to the service. For Linux diagnostics, sample `FDSize` in each process's
`/proc/<pid>/status` and compare changes with JVM safepoints and graph traces.
The [descriptor experiments](results/v0.2.3/burst/descriptors/README.md) show
why the client can observe a long delay before a graph starts.
If a recall node times out despite a full ranked list, compare both graph
phases with the client samples. The
[New node investigation](results/v0.2.3/burst/new-node/README.md) separates
Elasticsearch connection acquisition, query execution and response handling.
The [stability retest](results/v0.2.3/burst/stability/README.md) compares
fresh processes, startup work and graph timings. Repeat both burst commands
after several independent restarts. The first wave can fail even when all
levels of a preconditioned sweep pass.
Run a control without profiling. Starting a recording under load can stall
the JVM and change the outcome.

For a strict check of a fixed sweep, keep both `summary.json` and `samples.csv`.
The offline check requires every scheduled level, every phase and complete lists,
including warmup. Missing counters fail this check. Historical sweeps that omitted
warmup counters cannot establish a clean run. The usual QPS and latency thresholds
remain independent.

```bash
./benchmark/run.sh cluster --fixed --concurrency 8 16 24 32 64 128 256 \
  --warmup 100 --requests 8000 --output benchmark/.runtime/cluster-sweep
python3 -m benchmark.reporting.check_sweep benchmark/.runtime/cluster-sweep
```

## Results and CI

Each run creates a unique directory under `benchmark/.runtime/` or a new `--output` path.
It writes `report.md`, `curve.svg`, `summary.json` and `samples.csv` after each level. CSV timestamps are
monotonic nanoseconds. The version, rec-server ref, cluster rank-engine ref and fixture hashes describe the
driver's local distribution. Verify the deployed services match before publishing results.
Record hardware, model bundle, graph settings, warmup and data state alongside reviewed summaries.

The terminal summary and Markdown report flag warmup failures, missing or mismatched
graph counters and graph events by concurrency. Inspect them even when every measured
response is valid. A fallback can still produce a complete list. These diagnostics
leave the timed QPS and the configured validity and latency criteria unchanged.
With warmup enabled, `warmup_graph_counter_deltas` covers that phase separately
from `graph_counter_deltas`. Older measurements may only contain timed counters.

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

Quality CI runs `python3 -m unittest discover -s benchmark/tests -t . -v` with a loopback test server.
Run capacity tests separately on an isolated host. The [v0.2.1 baseline](results/v0.2.1/README.md)
shows how to follow a short probe with longer measurements near the limit.
