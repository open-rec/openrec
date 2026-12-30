# OpenRec v0.2.8 validation

## Local development acceptance on 2026-12-30

The test host ran Linux x86-64 with Docker, 192 logical CPUs and 1,007 GiB of
memory visible to Docker. The test used the sample data, isolated services and
fresh volumes. Both modes used cached base images. The development archive used
a compatible model from v0.2.7 after checking its inputs, catalog and output
hashes. The release workflow validates its own model and runs both packaged
launchers on the exact candidate commit.

| Check | Local result |
|---|---|
| Standalone | 55 applicable tests passed. The remaining 28 require Cluster. The final development archive was extracted and retested. |
| Cluster CPU | 83 tests passed, covering Kafka ingestion, Spark, Hive, recall publication, ranking, experiment attribution and browser interaction. |
| Console | 25 frontend and 190 backend tests passed, including PostgreSQL and Elasticsearch tests. |
| Browser | English desktop and mobile views, language persistence, experiment selection and read-only behavior. |
| GPU smoke | An NVIDIA H20 with PyTorch 2.10.0+cu129 loaded and scored LR models for item and user targets. Full Cluster regression used CPU. |

The initial warm-image runs reached the Web Demo in 83 seconds for Standalone
and 250 seconds for Cluster. A second Standalone run took 93 seconds. These are
single-host observations and exclude public downloads. After the Cluster run,
image tags, startup messages and documentation changed. Both mode preflights
were repeated. The release-branch E2E jobs check service startup and readiness.
They do not run the entire browser regression suite.

## Packaging and CI checks

- 253 Python tests passed in the distribution, autotest, benchmark and evaluation
  suites. The one PySpark case skipped on the host passed in the Spark image.
- Java 21 builds, Python/Flink/Spark parity, SDK and rank feature contracts passed.
  Two optional Java tests requiring an empty PostgreSQL database and a live
  Elasticsearch vector fixture were skipped in the local build.
- A separate CPU model build and installation check took 148 seconds with
  dependencies already available. Rechecking the cached model took 2 seconds.
- All 13 CPU images were saved, checked and reloaded in five groups. A deliberately
  corrupted archive was rejected. All 14 image build targets, including GPU, were
  resolved from Compose. The source, model and workspace checksums passed in a
  local packaging rehearsal using temporary pinned component commits.

For hosted results see [Quality](https://github.com/open-rec/openrec/actions/workflows/quality.yml?branch=release%2F0.2.8)
and [E2E](https://github.com/open-rec/openrec/actions/workflows/e2e.yml?branch=release%2F0.2.8).
See [CI](../docs/ci.md) for the acceptance gates and [autotest](../autotest)
for live regression instructions.
