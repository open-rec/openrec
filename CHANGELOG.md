# Changelog

## 0.2.3 — Unreleased

- Add three KuaiRand time windows, paired event-time controls, feature drift and
  item history metrics. Bootstrap build 20 supports relative time and explicit
  missing history. Keep the absolute-time LR baseline for the default graph.

- [Evaluate](evaluation) For you, Popular and New arrivals through the Web Demo
  on held-out clicks. Compare complete strategies by tab and deployment mode with
  [v0.2.2 baselines](evaluation/results/v0.2.2/tabs/README.md).
- Replay [KuaiRand-1K and EB-NeRD](evaluation/results/v0.2.2/public/README.md)
  with private user-level pairing, coverage checks and ranking diagnostics.
- Let [benchmark](benchmark) enforce an optional P99 budget alongside response validity.
  Report JVM CPU time, heap usage, garbage collection pauses and per-node mean timings.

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
  Compare valid throughput and latency at matching loads with `benchmark/compare.py`.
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
