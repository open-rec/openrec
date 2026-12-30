# Changelog

## 0.2.8 — 2026-12-30

- Run Standalone or Cluster from a single workspace with pinned source snapshots, prebuilt Java applications, a verified sample model and local builds from the included sources.
- Check host prerequisites and port conflicts before startup. Use CPU ranking and training by default in the workspace, with an optional local GPU ranking build.
- Switch between English and Simplified Chinese in the Web Demo and console. Explore recommendation explanations and graph editing in the [product tour](https://github.com/open-rec/.github/blob/master/docs/tour.md).
- Use the same workspace and startup commands for CI and local runs. Publish the validated archives and checksums. Keep independent scheduled and manual checks.

## 0.2.7 — 2026-12-30

- Unify Standalone, Cluster and platform launchers under `deploy/`. Adapt the Web Demo to phone, tablet and desktop layouts.
- Edit item and user Runtime graphs with reusable recall components, typed dependencies and server validation. Record catalog and publication history.
- Configure and synchronize ranking models independently for items and users. Reorganize Spark jobs, stream projections and SDK contract tests.
- Refresh both organization profiles and align the experiment compatibility lock with the distribution.

## 0.2.6 — 2026-12-29

- Restore verified serving graphs, experiment plans and console history with SQLite on Standalone and PostgreSQL in Cluster.
- Offer two application replicas per service in Cluster, with separate readiness checks, model synchronization and per-instance monitoring.
- Recover pending experiment facts after Kafka outages and display experiment plan convergence in the console.
- Reject stale configuration changes and add optional admission limits without changing recommendation policies.
- Exercise failover, delivery and mixed traffic during daily publication. Check organization architecture diagrams before release.

## 0.2.5 — 2026-12-29

- Run online A/B experiments with stable IDs, scoped traffic, versioned graphs and read-only Web Demo previews.
- Attribute exposures and clicks to the served list, compare groups by revision and inspect promotion blockers.
- Retry rank training when the shared Spark runner explicitly rejects a submission before execution.
- Surface partial failures from the rec-server Elasticsearch bulk helper.
- Extend console diagnostics, exclude Cluster-only scrapes from Standalone, correct dashboard units and check organization profiles and the experiment lock before publishing.

## 0.2.4 — 2026-12-28

- Group Airflow execution, dependencies and versioned daily recall configuration under
  **Airflow 自动化** in rec-console. The configuration and execution APIs keep their existing paths.
- Split rec-console into seven pages with shared JSON requests, error reporting and page controls.
  Cluster returns the workflow catalog in `GET /api/config`.
- Define Airflow metadata, recall algorithms and configuration limits in one
  [workflow catalog](deploy/cluster/airflow/README.md#workflow-catalog). Verify the bundled
  console copy in CI and build both daily recall DAGs with one factory.
- Share startup helpers between Standalone and Cluster. Check host ports before model
  preparation and prevent concurrent launches from the same checkout when `flock` is available.
- Organize [benchmark](benchmark/README.md#module-layout) and [evaluation](evaluation/README.md#module-layout)
  by workload and move each suite to its own `tests/` directory. The shell entry points are
  unchanged. Run Python helpers with their new package names from the distribution root.

## 0.2.3 — 2026-12-28

- [Evaluate](evaluation) all three Web Demo tabs using complete serving graphs,
  historical cutoffs and held-out feedback. Include [KuaiRand and EB-NeRD](evaluation/results/v0.2.3-dev/public/README.md),
  rolling windows, paired user comparisons and ranking diagnostics.
- Publish Hot and New as versioned Elasticsearch snapshots. In Cluster,
  data-processor projects live item changes. Standalone reads snapshots only.
  Preview both boards by scene in rec-console without recording exposures.
- Support incremental rank feature refresh, deterministic training and optional
  relative event-time encoding. Catalog 19 adds online support for four temporal
  features. Bootstrap build 21 retains absolute time as the default.
- Extend [benchmark](benchmark) with P99 limits, JVM and graph metrics,
  feature visibility probes and mixed-load endurance checks. Count degraded
  recommendations separately from successful HTTP responses.
- Verify Cluster graphs concurrently and increase admission gradually for each burst.
  Add [burst and fixed-sweep checks](benchmark/README.md#burst-validation)
  for complete ranked lists and graph health through warmup and timed traffic.
- Use the rec-server container launcher for local-source deployments too.
  It prepares the Linux file descriptor table before starting the JVM.
- Reduce JSON provider discovery and shared parser buffer contention in rec-server.
  Cluster now runs 768 initial probes in batches of eight. Standalone keeps serial startup.
- Keep other console routes responsive while a Grafana dashboard waits for an upstream response.
- Extend [Autotest](autotest) with New board lifecycle, preview and deletion checks.

## 0.2.2 — 2026-12-27

- Move the canonical feature catalog and bootstrap bundle management under `model/`.
  Both modes default to this directory. Precomputed rank and recall files travel in a
  separate model ZIP with a SHA-256 checksum. Existing custom roots remain supported.
- Inject the OpenRec dashboard, application scrape jobs, replicated topics and scheduler
  configuration from `platform/`. Use the distribution wrappers for OpenRec deployments.
- Wait for the HiveServer2 Thrift listener before Cluster runs its SQL and Tez checks.
- Integrate the standalone and cluster regression suites under `autotest/`. Run
  `./autotest/run.sh <mode>` from the distribution without a separate test checkout.
- Add an item recommendation benchmark with adaptive concurrency and
  [per-mode comparisons against v0.2.1](benchmark/results/v0.2.2/README.md).
  Compare valid throughput and latency at matching loads with `python3 -m benchmark.reporting.compare`.
- Reduce Elasticsearch vector hit and Redis item decoding work in rec-server.
  Tune connection pools and default to 20 blocking threads per Compose instance.
  Override with `SERVER_BLOCKING_THREADS` for other workloads.
- Reduce ranking payloads for compatible models and serialize typed score batches.
  Rec-server sends full candidate contexts for older engines and models that need them.
- Cancel graph timeout tasks when nodes finish, releasing candidate lists promptly.
  Standalone startup now keeps both JVMs on one NUMA node on large local Linux
  hosts when possible. Set `OPENREC_STANDALONE_CPUSET` to override the selection
  or pass an empty value to leave placement to Docker.

## 0.2.1 — 2026-12-26

- Reject unsafe push commands and restore user top-K ordering and ranking fallback.
- Align millisecond mutation ordering and time-bounded feature snapshots across engines.
- Validate staged indexes before alias changes and check sequence aliases in daily DAGs.
- Read the Web Demo's hot and new tabs from the active Elasticsearch tables via rec-server.
- Refresh the console API and frontend build dependencies.
- Use activation history for rollback, recover pending operations and preserve exposure data.

## 0.2.0 — 2026-10-18

- Coordinate the refactored online service, offline jobs, ranking, streaming, console and SDKs with immutable component commits.
- Refactor initialization, relocate deterministic fixtures under data/test and support local-image regression.
- Use Elasticsearch-only recall and bootstrap build 19 with optional language vectors in both deployment profiles.

## 0.1.0 — 2026-10-05

First coordinated release. See [release notes](https://github.com/open-rec/openrec/blob/v0.1.0/RELEASE_NOTES.md) for features, compatibility and known limitations.
