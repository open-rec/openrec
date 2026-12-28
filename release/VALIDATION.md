# OpenRec v0.2.3 validation

## Latest local stability checks on 2026-12-28

The [stability report](../benchmark/results/v0.2.3/burst/stability/README.md)
separates the current candidate from earlier failures. The component updates
select the JSON-P provider on startup, reuse per-thread Jackson buffers
for Redis batch reads and increase initial Cluster probes to 768. Standalone
keeps serial warmup. Node budgets, worker counts and the ranked-list
contract stayed unchanged.

All 205,500 requests in the final nine runs returned complete lists with
matching graph counts and no node failures, timeouts or cancellations.
That includes 2,700 client warmup requests. Cluster contributed 146,600
requests across two sweeps and six restarts for burst tests. Standalone
contributed 58,900 requests. The checks ran on isolated serving stacks
without concurrent writes. At 256 clients the final Cluster P99 reached
1.25 seconds. Choose capacity against the application's latency target.

The revised server passed 210 tests with the same three skips. Console
lint and 87 tests passed, including the real Elasticsearch lifecycle cases.
With a Grafana response held open, a separate local HTTP test completed ten
configuration requests before the dashboard response was released.
All 76 distribution and 46 benchmark tests passed, including the Spark
history checks. The manifest, catalog, documentation links, shell and
Compose checks passed.

Both modes ran the same final server JAR on the full functional stacks.
The [end-to-end table](#end-to-end-checks) was reproduced with 43 passing
Standalone cases and 69 Cluster cases. In Cluster, the 768-probe startup
verified item and user routes. Entity deletion, feature parity, analytics,
demo history, daily recall publication and model lifecycle checks passed.
The browser trained and deployed LR, FM and LightGBM and restored the
previous release. The local harness refreshed the mapped inference port
after rank-engine restarts. An earlier test attempt had used a stale port
and failed four API cases. The final run included the complete API suite.

The tables and investigations below retain earlier measurements so the
changes to the candidate and test harness can be tracked.

## Local acceptance on 2026-12-28

These results cover local candidate sources with JDK 21 and CPU inference.
The distribution and six components use version 0.2.3. The unchanged platform
uses the revision in the [manifest](openrec.json). The [component list](COMPONENTS.md) records the
exact commits used for distribution CI.

| Check | Local result |
|---|---|
| Distribution | Manifest and Markdown links, catalog synchronization, Bash and ShellCheck, Compose configuration, Python syntax and repository policy passed |
| Python suites | 75 distribution, 39 benchmark including Spark history audit, 45 evaluation, 27 Autotest runner and 35 experiments tests passed |
| Ranking and training | 215 rec-algorithm and 178 rank-engine tests passed. Ten optional rank-engine cases skipped |
| Java | 200 rec-server, 37 data-processor, 15 initializer, 3 demo and 7 SDK tests passed. Three server tests and one initializer test skipped |
| Other clients | Seven Python SDK tests, Ruff, Go vet and Go tests passed |
| Control plane | 86 tests including real Elasticsearch publication, rollback and version retention for Hot and New passed. Lint and frontend build passed |
| Contracts | Rank and SDK transport checks, Java component builds, Python/Flink/Spark feature parity, evaluation preparation and popularity baseline passed |
| Sample bundle | Clean CPU rebuild, ZIP packaging, SHA-256 verification and installation into an empty directory passed. Catalog 19 has 264 feature definitions and the fitted feature check covered 92 references |

The JVM skips cover two ignored service tests and two external language
embedding tests. The Docker checks exercised Redis and Elasticsearch through
the application APIs. External embedding inference and GPU inference remain
outside this CPU acceptance run.

## Burst follow-up on 2026-12-28

The earlier acceptance table describes the original local candidate. The
follow-up reran rec-server (208 passed and three skipped), the 75 distribution
tests, 46 benchmark tests including the Spark audit, feature and SDK contracts,
manifest checks, Compose validation, ShellCheck and distribution policy.
The [Cluster burst report](../benchmark/results/v0.2.3/burst/README.md)
includes failed measurements. Both 16-core sweeps failed the strict audit.
The complete browser, streaming and training suites below predate this change.

## Linux launcher retest on 2026-12-28

The [descriptor investigation](../benchmark/results/v0.2.3/burst/descriptors/README.md)
used a rebuilt rec-server image and isolated Redis, Elasticsearch and CPU
rank-engine services. The 20-thread sweep passed all 58,900 checks. All 58,900
replies in the 32-thread sweep were complete but one New timeout failed the
strict audit. Separate cold and repeated waves returned 9,600 complete ranked
lists with clean graph counters. Standalone passed 220 requests after the
isolated harness set the same Redis port as the shipped Compose service.

The component tests passed 208 with three skips. All 76 distribution tests and
46 benchmark tests passed, including the local Spark audit. The launcher kept
Java as PID 1, preserved arguments and skipped preallocation under low limits.
The original full-stack checks predated the launcher.

## Cluster New node investigation on 2026-12-28

The [per-search measurements](../benchmark/results/v0.2.3/burst/new-node/README.md)
identified repeated JSON provider discovery in the Elasticsearch client.
At 64 clients with 32 API workers, a diagnostic agent that reused the
provider reduced mean New P99 across two runs from 55.32 to 38.10 ms.
Both reuse runs passed. One of the two original runs timed out in New.
The agent affects all ES branches and is excluded from the candidate.
A separate profiling run had JVM stalls and 33 HTTP 500 responses
over two phases. The [run audit](../benchmark/results/v0.2.3/burst/new-node/audit.csv)
includes those failures and four HTTP 500 responses involving Filter in a
separate 32-worker run with extracted dependencies.

The subsequent stability checks used the packaged server without the
diagnostic agent. They included fresh restarts and repeated fixed sweeps.

## End-to-end checks

Both [Autotest](../autotest) full suites used isolated Docker networks, fresh
volumes, loopback ports and the same committed CSVs. Locally built JARs,
frontend assets and Python sources ran with existing runtime images. The
harness mapped service names and ports for isolation and ran the bootstrap
steps separately. A clean checkout with the published component refs and
the standard start scripts still needs CI verification.

| Mode | API | Web Demo | Browser | Model browser | Mode-specific skips |
|---|---:|---:|---:|---:|---:|
| Standalone | 14 | 12 | 17 | 0 | 26 |
| Cluster | 30 | 12 | 26 | 1 | 0 |

- Standalone initially returned HTTP 503 on the user route because the local
  harness had warmed only the item route. Repeating the complete suite after
  the two-route warmup used by `standalone/start.sh` passed. Pushing an item
  left the published New board unchanged.
- Cluster passed bootstrap, ingestion, deletion, feature parity, analytics,
  demo history, all seven daily recall publications and the board previews.
  Unpausing the daily DAG also scheduled an older date with no input. The
  empty Hot publication failed safely. The explicit run with populated input
  completed and verified the serving aliases. Check historical partitions
  before enabling a daily schedule on a new installation.
- An item already in the published New snapshot was deleted, reinserted in
  another scene, moved back and expired. Preview checks verified that the
  old snapshot could neither resurrect the item nor cause duplicates.
- Offline LR and FM training completed while rank-engine was stopped.
  Publication, inference, rollback and restart recovery passed, followed by
  the browser model lifecycle check.

## Load tests

The [throughput report](../benchmark/results/v0.2.3/README.md) covers 448,000
matched requests and 112,000 follow-up requests. The candidate returned complete
lists in all timed samples. Cluster still recorded three New timeouts and
HTTP 500s during warmup. See the burst follow-up above for the new runs.
The updated driver was verified separately with 10 warmup and 100 timed
executions at each of two levels. Historical summaries preserve the original
counter scope.

The [mixed workload](../benchmark/results/v0.2.3/endurance/README.md) passed
12 five-minute windows with 554,411 complete ranked lists, 3,600 fresh
items, 115,200 clicks and six offline training jobs. The workload and settings
differ from the capacity sweeps.

## Reproduce the checks

Use a fresh workspace with the [companion sources](COMPONENTS.md). Run the
following from the distribution directory with dependencies installed. The
full suites modify their fixtures and must use disposable deployments.

```bash
python3 scripts/release/validate_distribution.py --require-immutable
./scripts/ci/validate.sh
python3 -m unittest discover -s scripts/tests
python3 -m unittest discover -s benchmark
python3 -m unittest discover -s evaluation -t .
python3 scripts/ci/verify_rank_feature_contract.py
python3 scripts/ci/verify_sdk_feature_contract.py
./scripts/ci/build-components.sh
./scripts/ci/verify-feature-parity.sh
```

## GitHub Actions

Use the [release branch history](https://github.com/open-rec/openrec/actions?query=branch%3Arelease%2F0.2.3)
to check [Quality](https://github.com/open-rec/openrec/actions/workflows/quality.yml),
[Standalone E2E](https://github.com/open-rec/openrec/actions/workflows/standalone-e2e.yml)
and [Cluster E2E](https://github.com/open-rec/openrec/actions/workflows/cluster-e2e.yml).
All three must pass on the tagged commit before
[publication](https://github.com/open-rec/openrec/actions/workflows/release.yml).
The [CI guide](../docs/ci.md) explains the shared-runner overrides.
See the [previous validation record](https://github.com/open-rec/openrec/blob/v0.2.2/release/VALIDATION.md)
for v0.2.2.
