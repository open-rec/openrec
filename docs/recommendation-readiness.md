# Recommendation startup readiness

The distribution requires the companion rec-server and bigdata-platform refs in
`release/openrec.json`. `/health` remains a liveness/control-plane check. Business recommendation
traffic is admitted only after `/ready` returns HTTP 200; an unready recommendation route returns
HTTP 503. Push and query APIs remain usable during data initialization.

The startup sequence is:

1. Load fixture data and start dependencies.
2. Start rec-server with a representative fixture user configured for automatic restart warmup.
3. Run the complete recommendation graph with an independent warmup budget (10-second request,
   2-second node floor by default), without changing the published graph or writing exposures.
4. Require three consecutive successful rounds under the configured normal request/node budgets.
5. Mark the covered target/experiment graphs ready, run product smoke assertions, then start Web Demo.

Standalone uses `scripts/runtime/wait-recommendation-ready.py`; the cluster bootstrap DAG uses the same
server API. Airflow receives `SERVING_GRAPH_TOKEN` from the platform Compose environment. Keep
this value consistent with rec-server when overriding it. The internal POST is authenticated and
returns 202; `/ready` reports progress and returns 503 until verification succeeds.

Both launchers configure automatic restart warmup for the default item and user graphs.
A restart discards additional samples sent by POST. Reapply them on every replica before
serving custom routes. In [HA mode](reliability.md), check readiness per instance.

## Restarting rec-server alone

With the bundled fixture loaded, run this command from the distribution repository after
the server starts. Export the matching `SERVING_GRAPH_TOKEN` if you changed the default.

```bash
python3 scripts/runtime/wait-recommendation-ready.py --user-id user_0 --target item --target user
```

For custom data, set `--user-id` and `--scene` to match your data. If you serve additional
experiments, scenes or vector queries, submit all representative samples together through
`/internal/recommendation-warmup`. Each call replaces the active sample list. Graph changes
automatically rewarm that list. A failed attempt resets the verification streak. After the
retry limit, fix the underlying cause and submit the samples again.

## Cluster startup under burst traffic

Cluster sends 768 probes by default, shared across the configured samples in batches of 8.
A round always covers every sample, even if the sample count exceeds the configured
request budget. The three normal-budget rounds each run at least 8 probes, covering
all samples. A scoring error with ranking enabled fails the probe. The normal live
fallback remains available. Each failed batch drains before a retry starts.

| Cluster environment | Default | Meaning |
|---|---:|---|
| `RECOMMEND_WARMUP_REQUESTS` | 768 | Initial graph executions per attempt, 1–1,024 |
| `RECOMMEND_WARMUP_CONCURRENCY` | 8 | Maximum simultaneous probes, 1–32 and at most the request budget |
| `SERVER_BLOCKING_THREADS` | 20 | Compose ceiling shared by blocking API work |

Check `/ready` for `warmupRequests`, `warmupConcurrency` and `admissionLimit`.
The last value is zero before verification. The item and user APIs then share up to
8 concurrent recommendations, growing by one after each 96 normally returned calls.
Under continuous load the limit reaches 20 after 1,152 completions or 32 after 2,304 with a 32-thread executor.
The increment interval is the request budget divided by the concurrency, rounded up.
Once no recommendation is running or waiting for a slot, the next burst starts at
the verified concurrency again. This runs on the blocking workers. Short bursts can
spend longer in the queue.
Client latency includes this wait. No graph or node deadline increases.

A new graph starts a fresh ramp. Use both warmup settings at 1 for the serial behavior
used by Standalone. Check [synchronized bursts and the fixed sweep](../benchmark/README.md#burst-validation)
after changing settings. Probe traffic can be significant for expensive custom nodes.
The [local stability retest](../benchmark/results/v0.2.3/burst/stability/README.md)
reports the extra startup time and measures the first 100 simultaneous requests
separately from sustained traffic.

### New connections on Linux

The rec-server container and the local-source overlay use the same launcher in
both modes. With a soft file limit of at least 1,024, Bash temporarily opens
descriptor 1,023 before it starts Java. The descriptor closes immediately.
This prepares a table with at least 1,024 slots while the launcher has one thread.
It leaves the file limit, request deadlines and graph configuration unchanged.

If short bursts still stall, compare `FDSize` in `/proc/1/status` inside the
container with the peak number of open files and sockets. Larger bursts can
still grow the table. Check the client and any port forwarder separately.
See the [descriptor experiments](../benchmark/results/v0.2.3/burst/descriptors/README.md)
for a case where the delay occurred before requests reached rec-server.

Container healthchecks intentionally use liveness to avoid a bootstrap dependency cycle. An external
load balancer must use `/ready` for admission. A successful `/health` or rec-console
dependency check establishes control-plane availability only.

Rollback requires matching component refs and startup scripts: older servers do not implement the
readiness endpoints. The Kafka envelope is unchanged.

## Initial readiness rollout verification (historical)

- rec-server: full Maven tests, 146 passed and two existing tests skipped; covers admission over real
  HTTP, warmup authentication, isolated deadlines, normal-budget streaks, graph invalidation and
  exposure suppression.
- SDK: six tests passed, including HTTP 503 transport handling.
- Distribution scripts: 23 tests passed, including readiness polling and persistent failure handling.
- Standalone: complete source-build startup passed, followed by two cold restarts. Both reached READY
  after one independent warmup and three normal-budget rounds; requests before readiness were 503,
  exposure records were unchanged by probes, and ten subsequent business recommendations succeeded.
- Cluster: `RECOMMEND_DEADLINE_MS=10000 OPENREC_GRAPH_NODE_TIMEOUT_MS=1000 ./deploy/start.sh cluster --local`
  passed with the CI functional budgets, including Kafka/processor feature parity, ranked recommendations
  and ingestion. All 13 tasks in `openrec-start-20261005T022508Z` succeeded; the readiness warmup task
  completed before recommendation smoke. These are local integration results, not a remote CI run.

## Recall availability versus final selection

Both startup smoke checks send `debug: true` and require a successful, non-empty diagnostic
for each fixture-backed channel in `data.recallDiagnostics`. This additive response field
requires the companion rec-server ref pinned in `release/openrec.json`; missing diagnostics
fail the check rather than silently falling back to final-result attribution.

Diagnostics count candidates before filtering, de-duplication, ranking and truncation. One
item recalled by item-CF and UserCF proves both channels supplied candidates, even if its
primary `recallFrom` is item-CF or it is absent from the final twelve results. Final results
must still be non-empty; cluster requires rank scores for every returned item, while
standalone requires ranking to remain bypassed. Empty, failed, timed-out or disabled required
recall nodes remain acceptance failures. These checks do not assert a final channel quota.

Regression verification (2026-10-05): the isolated cluster reused the exact model bundle that
previously failed UserCF coverage on seven attempts. With the new diagnostics, all 13 tasks in
`openrec-start-20261005T045336Z` passed, including recommendation and ingestion smoke. A captured
response still omitted UserCF from the final twelve results while reporting `SUCCESS` and five
UserCF candidates; all twelve results had rank scores. CI resource and deadline settings were
used, with a cached same-version PyTorch development base for the offline runner due to Docker
Hub connectivity. This is a local regression run, not a remote CI result.

The updated standalone source-build startup also passed all recall-node checks and restored
Web Demo readiness. Component verification: 151 Java tests (149 passed, two existing skips),
six SDK tests, and 28 distribution script tests passed. Distribution policy and syntax checks
passed; ShellCheck was unavailable on this host.

Final-commit cluster startup regression also passed in
`openrec-start-20261005T051839Z` with rec-server `211a237` and distribution `af8a8eb`.
All 13 Airflow tasks succeeded, `/ready` reported three consecutive successful verification
rounds, Kafka/Spark/Redis feature parity passed, and Web Demo returned HTTP 200. This repeated
local check used the CI resource/deadline configuration and the same cached offline-runner base
noted above; it did not rerun remote GitHub CI.
