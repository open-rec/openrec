# OpenRec v0.2.4 validation

## Scope

The release changes the distribution and rec-console. The six other pinned
repositories match v0.2.3. The [previous measurements](https://github.com/open-rec/openrec/blob/v0.2.3/release/VALIDATION.md)
describe the serving stack tested for that release. They do not measure this
candidate.

## Local regression checks

- Console lint, 115 backend tests including the Elasticsearch lifecycle
  cases, 10 frontend tests and the production frontend build passed.
- Before versioning, 30 Cluster and 9 Standalone console browser and API
  checks exercised the UI with isolated upstream services. Cluster checks
  included the unified Airflow page, DAG configuration and confirmation dialogs.
  These tests complement the full deployment workflows below.
- 89 script tests, 47 benchmark tests, 46 evaluation tests and 27 autotest
  runner tests passed. The benchmark test that needs PySpark ran in the Spark
  4.0.4 container. The fixture split produced 886 cases for the popularity baseline.
- Java 21 builds, rank and SDK contracts, and the Python, Flink and Spark feature
  parity checks passed. The sample model bundle passed checksum verification
  and installation into an empty directory.
- The Airflow catalog is checked against the console snapshot. The startup
  suite exercises port conflicts and launch locking without stopping a live
  deployment.

## Reproduce the checks

Use a fresh workspace with the [companion sources](COMPONENTS.md). Run the
following from the distribution directory with dependencies installed. The
full suites modify their fixtures and must use disposable deployments.

```bash
python3 scripts/release/validate_distribution.py --require-immutable
./scripts/ci/validate.sh
python3 -m unittest discover -s scripts/tests
python3 -m unittest discover -s benchmark/tests -t .
python3 -m unittest discover -s evaluation/tests -t .
python3 scripts/ci/verify_rank_feature_contract.py
python3 scripts/ci/verify_sdk_feature_contract.py
./scripts/ci/build-components.sh
./scripts/ci/verify-feature-parity.sh
```

## GitHub Actions

Use the [release branch history](https://github.com/open-rec/openrec/actions?query=branch%3Arelease%2F0.2.4)
to check [Quality](https://github.com/open-rec/openrec/actions/workflows/quality.yml),
[Standalone E2E](https://github.com/open-rec/openrec/actions/workflows/standalone-e2e.yml)
and [Cluster E2E](https://github.com/open-rec/openrec/actions/workflows/cluster-e2e.yml).
All three must pass on the tagged commit before
[publication](https://github.com/open-rec/openrec/actions/workflows/release.yml).
The [CI guide](../docs/ci.md) explains the shared-runner overrides.
See the [previous validation record](https://github.com/open-rec/openrec/blob/v0.2.3/release/VALIDATION.md)
for v0.2.3.
