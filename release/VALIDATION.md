# OpenRec v0.2.7 validation

## Local acceptance on 2026-12-30

The release candidate ran on one Linux Docker host with Java 21, Maven 3.9.9
and the bundled sample data. The test deployment isolated its networks,
volumes and container names and bound published Docker ports to loopback.
It built the four application images and the platform images from the
candidate sources with Docker layer caching. The launchers used their
normal startup checks and deadlines. Cluster ran again after the Spark
build started accepting a package index override. The counts below use
only the final run of each mode.

| Check | Result |
|---|---|
| Standalone | 51 passed. The 27 Cluster-only cases were skipped in this mode. |
| Cluster | All 78 tests passed, including 31 API checks, 12 Web Demo backend checks, 34 browser checks and one end-to-end model management scenario. |
| Attribution | A separate A/A check verified 24 recommendation lists, duplicate clicks and an unrelated request ID against the Spark report. |
| Model lifecycle | LR and FM trained with inference stopped. After restart, both versions were published and scored. Rollback restored `20261230-r0503551`. Browser tests covered LR, FM and LightGBM. |
| Runtime graphs | The component catalog exposed 15 item templates and 10 user templates. A third I2I channel compiled. Incompatible edges in both graphs returned HTTP 400 without changing the active version or checksum. |
| Daily recall | A scheduled Airflow run and a separate acceptance run completed. The latter published revision `r045946` through seven recall paths and verified the online responses after alias changes. |
| Replica recovery | 27 checks passed in a separate two-replica environment. These covered concurrent publications, PostgreSQL outages, model synchronization, application crashes, gateway failover and Kafka replay. |
| Model bundle | Built CPU artifacts from the raw fixture, checked 264 canonical features and 92 fitted references, verified the ZIP checksum, installed into an empty directory and repeated the install. |
| Optional semantic recall | Qwen3-Embedding-0.6B ran on an NVIDIA H20. The minimum cosine similarity between eight pairs of online and offline 1,024-dimensional vectors was 0.999998. Elasticsearch vector replacement and retrieval tests passed. |

## Component checks

- Distribution scripts passed 121 tests. Autotest passed 28, the benchmark
  harness passed 49 with local Spark and the evaluation protocol passed 46.
- Rec-server passed 245 tests across the default and opt-in PostgreSQL and
  live embedding runs. The console passed 190 backend tests, including
  PostgreSQL and Elasticsearch integration, and 25 frontend tests.
- Rank-engine passed 242 tests with CUDA and 232 on CPU. The ten CUDA cases
  were skipped in the CPU run. Rec-algorithm passed 227 tests.
- Data-processor passed 40 tests. Python, Flink and Spark produced consistent
  feature values. The three SDKs used shared fixtures. Go passed with the
  race detector, and the Python and Go fields matched eight Java models.

The [component revisions](COMPONENTS.md) and [experiment lock](https://github.com/open-rec/experiments/blob/release/0.2.7/openrec_experiments/compatibility.json)
identify the source set. The counts above cover overlapping suites and
exclude setup and teardown. These are functional checks on a single host.
The [v0.2.6 development comparison](../benchmark/results/v0.2.6-dev/README.md)
remains a historical measurement. No new throughput claim is made here.

## Dependency review

The console frontend lockfile passed npm audit. A targeted pip-audit check
of directly declared console and common ranking dependencies found
[GHSA-fhjh-xqqj-cjf5](https://github.com/advisories/GHSA-fhjh-xqqj-cjf5)
in LightGBM 4.7.0. The [model security notes](../RELEASE_NOTES.md#model-security)
describe the affected prediction mode and deployment precautions. The scan
did not cover all transitive packages, JVM libraries or container layers.

## Reproduce

Use separate, disposable deployments. The full suite writes events,
publishes indexes and trains and activates models. See the
[autotest guide](../autotest/README.md) for dependencies and teardown.

```bash
./scripts/release/checkout-components.sh
./scripts/ci/validate.sh
./scripts/ci/build-components.sh
./scripts/ci/verify-feature-parity.sh
python3 autotest/run.py standalone --start --build-images --suite full
./deploy/stop.sh standalone --with-storage
python3 autotest/run.py cluster --start --build-images --suite full
(cd autotest && python3 -m pytest integration/test_ha_attribution.py --mode cluster --artifacts .runtime/attribution)
./deploy/stop.sh cluster
OPENREC_RELIABILITY_DATA=1 python3 autotest/run.py cluster --suite reliability
```

Use `--local` for the Cluster run to select the domestic package mirrors
used in the local test. Check [GitHub Actions](https://github.com/open-rec/openrec/actions?query=branch%3Arelease%2F0.2.7)
for Quality, Standalone E2E and Cluster E2E on the release branch. The tag
workflow checks the organization profiles, companion revisions, source
archive and CPU bundle again before publishing.
