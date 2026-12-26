# Changelog

## Unreleased

- Move the canonical feature catalog and bootstrap bundle management under `model/`.
  Both modes default to this directory. Precomputed rank and recall files travel in a
  separate model ZIP with a SHA-256 checksum. Existing custom roots remain supported.
- Inject the OpenRec dashboard, application scrape jobs, replicated topics and scheduler
  configuration from `platform/`. Use the distribution wrappers for OpenRec deployments.

- Integrate the standalone and cluster regression suites under `autotest/`. Run
  `./autotest/run.sh <mode>` from the distribution without a separate test checkout.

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
