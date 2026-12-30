# End-to-end CI

## Runner tiers

Quality, standalone, and cluster workflows use GitHub-hosted Ubuntu runners. The full cluster was
designed for at least 16 CPU cores, 32 GiB RAM, and 100 GiB free storage, so its hosted-runner job
uses reduced development heaps, limits Compose build concurrency, and reduces Spark executor cores.
These limits are CI acceptance sizing rather than production recommendations.

| Event | Checks |
|---|---|
| Pull request | Quality |
| Push to `release/**` | Quality and a single `E2E` run covering Standalone and Cluster |
| Push to `master` | No push build |
| Schedule or manual dispatch of `Standalone E2E` or `Cluster E2E` | Only the selected mode |
| Manual dispatch of `E2E` | Both modes |
| Push of `v*` | Release verifies and publishes the candidate |

Check the runs for the exact commit before dispatching a new run. Restrict release
branch writes to maintainers because Cluster starts a large Docker topology.

## What is built once

1. The [E2E workflow](../.github/workflows/e2e.yml) resolves the manifest and checks
   the feature catalog. The CPU model cache key covers the distribution version,
   artifact contract, fixtures, training sources, dependencies and feature definitions.
   The installer checks the ZIP, model outputs and input hashes on every hit. A missing
   or invalid bundle triggers training. Maven builds the runnable workspace once.
2. For a dual-mode run, five parallel jobs build the Standalone, streaming, storage,
   training and CPU ranking images from the resolved Compose definitions. Each Bake
   target has a separate BuildKit cache scope. CI uses upstream sources.
3. Standalone and Cluster run concurrently on separate hosts. Each checks the workspace
   checksum, loads its commit-specific images and starts the packaged launcher. Standalone
   downloads only its own image group. A single-mode run builds on the test host and
   skips transferring image archives. Cluster also checks history joins across partitions
   using PySpark in the candidate Spark image before starting the platform.
4. On a stable tag, Release checks Quality and the full E2E run for that exact commit on
   `release/<version>`. It checks all six artifacts before publishing. The workspace,
   model and five image groups come from that E2E run. Only the optional GPU image is
   built at tag time. The CPU run provides no GPU acceptance result.

Candidate artifacts expire after **three days**. If they expire or are incomplete,
re-run all jobs in the original dual-mode E2E run, then retry Release on the same tag.
Single-mode checks cannot satisfy the publication gate. See [Releasing](releasing.md).
Inspect job summaries for checkout, model, packaging, image transfer and startup
timings. Compare the elapsed time for the whole run, including Bake and artifact
steps, across cold and warm caches. Parallel job durations overlap.

## Test ownership

- Component unit tests remain in their component repositories.
- `quality.yml` detects cross-repository build and contract drift. For release versions it
  also compares the local README, release notes, validation and component table against the manifest.
- `release.yml` checks the [public organization](releasing.md#verify-the-organization)
  at the release branches and pinned component revisions before publishing the GitHub Release.
  After publication and merge, a separate audit verifies the default branches.
- `e2e.yml` runs both launchers for release acceptance. The two mode-specific workflows reuse it.

The `autotest` job in Quality runs the [regression framework](../autotest) unit tests,
prints both full execution plans and collects API and browser cases for both modes.
Collection needs the Python Playwright package but does not install a browser or run live tests.
Run full functional regressions separately on a dedicated test deployment.

Every E2E workflow runs cleanup under `always()` and uploads diagnostic logs on failure.
The runner should also use an ephemeral VM or perform an independent post-job cleanup so an aborted
workflow cannot contaminate the next run.

The quality workflow checks out the Java components used by its compatibility build and every
component referenced by the standalone and cluster Compose definitions. Set `OPENREC_COMPONENTS`
to a space-separated list when running `scripts/release/checkout-components.sh` to select components; when
it is unset, the script continues to check out the complete manifest.
Fresh CI workspaces fetch a single revision per component with `OPENREC_SHALLOW=true`.
Local development uses tracking branches by default. Tag and commit pins use detached HEAD.

The quality Java compatibility build and feature parity gate share Maven settings and retry
failed dependency transfers up to three total attempts, waiting 10 and 20 seconds between attempts.
Each attempt forces Maven to recheck previously failed downloads (`-U`) and preserves console logs.
Compilation and test failures are not retried. Persistent repository failures still fail the job.

## Java and recommendation gates

The Quality Java job and the E2E workspace builder provision Temurin JDK 21. Source modules, SDK and example
applications target Java 21; Spark 4.0.4/Scala 2.13 and Flink 2.2.1 use matching Java 21 platform
images. Independent storage daemons retain their configured JVMs.

Both E2E jobs use `RECOMMEND_DEADLINE_MS=10000` and `OPENREC_GRAPH_NODE_TIMEOUT_MS=1000` for
functional acceptance on shared runners. Warmup first uses independent budgets, then verifies
with the deployment's normal configured budgets and opens `/ready`. These CI overrides are not
production latency targets. Docker `/health` checks establish process liveness only.

Recall smoke requires successful, nonempty per-node `recallDiagnostics` from a debug request
before final selection. It does not require every channel in the final twelve results: one item
can be recalled by several channels and later filtered or outranked. Final results remain
mandatory; cluster requires every result to have a rank score, while standalone verifies ranking
and Kafka are bypassed. Cluster ingestion smoke runs after recommendation smoke, so
`upstream_failed` means ingestion was not tested. See [readiness](recommendation-readiness.md).

## Reproducing cluster CI locally

Download `workspace-<sha>` and the `images-*` artifacts from the full E2E run.
Unpack the Actions archives into `packages/` and `images/`, respectively. The
following commands assume a fresh directory and a Linux host with Docker and zstd.

```bash
read -rp "Full commit SHA from the E2E run: " GITHUB_SHA
export GITHUB_SHA
(cd packages && sha256sum -c openrec-workspace-*.sha256 openrec-model-*.sha256)
mkdir candidate
tar xzf packages/openrec-workspace-*.tar.gz -C candidate --strip-components=1
for group in standalone stream storage training cpu; do
  candidate/openrec/scripts/release/build-images.sh "$group" --load "$PWD/images"
done
candidate/doctor.sh cluster
candidate/start.sh cluster
```

The [workflow](../.github/workflows/e2e.yml) lists all resource overrides, including
ES and Spark worker heap sizes, executor cores and daemon limits. Use `--local`
for local mirrors. See [the workspace guide](workspace.md) for source builds.

Record the model manifest/output hashes, image versions and graph configuration when comparing
runs. Use an isolated workspace and independent volumes for a clean-data reproduction; do not
delete an existing deployment's data just to match CI. Cached models and Redis event/model-release
state must not be assumed equivalent to a fresh runner.

Startup installs Hive tables, loads the fixture, starts services and checks feature parity before
triggering Airflow. `openrec_cluster_bootstrap` then checks dependencies, performs authenticated
warmup, verifies recommendations and sends a uniquely named user through Kafka/processor/Redis.
Other lifecycle/rollback scripts are separate acceptance flows and are not all run by startup.

On failure, inspect the matching run ID and task in Airflow. The startup error handler saves
business-service, scheduler and processor logs under `deploy/cluster/.runtime/logs/` before
stopping services; CI also uploads `.runtime/`. Use request IDs to correlate debug diagnostics
with `graph_trace`. These are application logs, not a guaranteed redacted export.
