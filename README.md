# OpenRec

[![Quality](https://github.com/open-rec/openrec/actions/workflows/quality.yml/badge.svg)](https://github.com/open-rec/openrec/actions/workflows/quality.yml)
[![Standalone E2E](https://github.com/open-rec/openrec/actions/workflows/standalone-e2e.yml/badge.svg)](https://github.com/open-rec/openrec/actions/workflows/standalone-e2e.yml)
[![Cluster E2E](https://github.com/open-rec/openrec/actions/workflows/cluster-e2e.yml/badge.svg)](https://github.com/open-rec/openrec/actions/workflows/cluster-e2e.yml)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)

OpenRec is an open-source recommender system for **items and users**. Start with a movie
recommendation on one machine. Send feedback, inspect the candidates each retrieval method
supplies, then use the same API with streaming features and trained ranking models in a cluster.

[Quick start](#quick-start) · [First request](#send-a-recommendation-request) · [Deployment modes](#deployment-modes) · [Benchmark](#benchmark) · [Evaluation](#evaluation) · [Autotest](#autotest) · [Architecture](docs/architecture.md) · [Discussions](https://github.com/orgs/open-rec/discussions) · [简体中文](https://github.com/open-rec/.github/blob/master/profile/README.zh-CN.md)

## Quick start

Use a fresh directory on a Linux development machine with Git, Bash, Docker Compose v2,
JDK 21, Maven 3.9+, Python 3, curl and rsync. The demo runs on CPU. If you have several JDKs,
point `OPENREC_JAVA21_HOME` or `JAVA_HOME` at JDK 21.

```bash
git clone --branch v0.2.4 --depth 1 https://github.com/open-rec/openrec.git openrec-workspace/openrec
cd openrec-workspace/openrec
./scripts/release/checkout-components.sh
./standalone/start.sh
```

The checkout script places seven components next to the distribution at the exact revisions in
[the v0.2.4 manifest](https://github.com/open-rec/openrec/blob/v0.2.4/release/openrec.json).
The first start builds the services, imports 10,000 users, 10,000 items and 143,488 events,
then verifies a recommendation before opening the demo port. Run the remaining commands
from `openrec-workspace/openrec`.

1. Open the [Web Demo](http://127.0.0.1:12345), select a user and click a movie.
   Refresh the list to see recommendations after that feedback.
2. Open the [console](http://127.0.0.1:8095) to inspect the serving graph, from retrieval
   through filters and merging. Use [Grafana](http://127.0.0.1:3000) to inspect traffic.
3. If startup stalls, check [readiness](http://127.0.0.1:13579/ready) and the
   [warmup guide](docs/recommendation-readiness.md).

![OpenRec movie recommendations in the Web Demo](https://raw.githubusercontent.com/open-rec/.github/master/profile/images/rec_web_demo.png)

### Send a recommendation request

```bash
curl -fsS -X POST http://127.0.0.1:13579/api/recommend/item \
  -H 'Content-Type: application/json' -d '{
  "requestId": "standalone-1",
  "body": {
    "scene": "scene_0",
    "size": 10,
    "userId": "user_247",
    "deviceId": "device-1",
    "type": "click",
    "debug": true
  }
}'
```

Read `data.results` for the items the user will see. With `debug` enabled,
`data.recallDiagnostics` shows the candidate count and status of each retrieval node
**before** filtering and merging. A node can supply candidates even when none make the
final list. Standalone skips model scoring by default.

[HTTP API](https://github.com/open-rec/rec-server#api) · [Java, Go and Python clients](https://github.com/open-rec/sdk#api-mapping) · [Local Swagger UI](http://127.0.0.1:13579/swagger-ui/index.html)

### Stop the demo

Run `./standalone/stop.sh` to stop the applications. Use `./standalone/stop.sh --with-storage`
to stop the infrastructure too. Both commands preserve the data volumes. See the
[standalone guide](standalone) for manual setup and diagnostics.

Keep the sample credentials and ports on an isolated development network. The cluster
Compose setup is an integration environment. Review access controls, secrets and high
availability before deploying it to production.

## Deployment modes

| Concern | Standalone | Cluster |
|---|---|---|
| Primary use | Evaluation, development, small-to-medium integration | Distributed integration, training and publication |
| Ingestion | Direct Redis writes | Versioned Kafka mutations |
| New arrivals | Published Elasticsearch snapshot | Daily snapshot plus live item changes from data-processor |
| Historical storage | Bundled source data | HBase and partitioned Hive/HDFS data |
| Processing | Local loader and algorithms | Spark/Flink streaming and Spark batch jobs |
| Recall release | Local import to Elasticsearch aliases | Airflow + Spark + rec-console validation and activation |
| Ranking | Model scoring bypassed by default | Trained, evaluated, versioned rank models |
| Control plane | Monitoring, entities, serving graph | Full graph, recall, Airflow, analytics, model, and experiment operations |
| Required host resources | Developer workstation | Dedicated integration host or CI runner |

Use a separate host or stop standalone before switching modes. After the same checkout
steps, start the cluster on a host sized for the [full platform](cluster).

```bash
./cluster/start.sh
```

The following optional acceptance checks create or update test data in a running cluster.

```shell
./cluster/verify_daily_recall.sh
./cluster/verify_entity_delete.sh
./cluster/verify_feature_parity_e2e.sh
./cluster/verify_data_analytics.sh
./cluster/verify_rank_model.sh
```

See the [cluster guide](cluster) for prerequisites, startup ownership, endpoints, failure
diagnosis, and shutdown behavior.
For the local image/mirror configuration, start cluster with `./cluster/start.sh --local`.
Standalone startup does not need this flag.
Sample recall imports reserve the `r000` prefix. Scheduled daily publications start at `r001`.
This keeps same-day fixture indexes separate from immutable offline releases.

## OpenRec v0.2.4

Use **Airflow 自动化** in the Cluster console to configure daily recall,
inspect dependencies, run a workflow and follow its logs in one place.
The console and DAGs share a [workflow catalog](cluster/airflow/README.md#workflow-catalog).
Both startup scripts check for occupied ports before preparing models.

The [benchmark](benchmark/README.md#module-layout) and
[evaluation](evaluation/README.md#module-layout) guides map the new Python
package layout. Existing shell commands still work. Performance and quality
figures below retain the versions used for those measurements.

Startup builds missing sample artifacts locally. You can also install the
[verified CPU bundle](model) from the [v0.2.4 release](https://github.com/open-rec/openrec/releases/tag/v0.2.4).
Read the [upgrade and rollback guide](RELEASE_NOTES.md#upgrade-and-rollback)
before migrating an existing deployment.

[Release notes](RELEASE_NOTES.md) · [Component revisions](release/COMPONENTS.md) · [Validation](release/VALIDATION.md) · [Changelog](CHANGELOG.md) · [Releases](https://github.com/open-rec/openrec/releases)

## Autotest

Run the smoke suite against a running, isolated sample deployment. Pick the command that
matches the active mode. Python 3.10+ and the local Docker CLI are required.

```shell
./autotest/run.sh standalone
./autotest/run.sh cluster
```

Smoke checks service readiness, recall, ranking and user creation and deletion.
The [autotest guide](autotest) explains how to run API, Web Demo and Chromium tests
and inspect the HTML, JSON and JUnit reports. Cluster `--suite full` also exercises the
five lifecycle checks in `cluster/`, including daily publication and model rollback.
Use disposable data for full regression.

## Evaluation

[Hourly news replay](evaluation/results/v0.2.3-dev/news/README.md) compares
the entire For you graph as 41 articles enter the Elasticsearch New index.
On one six-hour EB-NeRD diagnostic, Recall@10 was 26.43% for Standalone,
35.87% for Cluster Binary and 39.25% for Cluster LambdaRank. Binary reached
the most articles. The original bootstrap models missed the default AUC
gate. The report includes both runs, ingestion delays and a mixed load test.

[Cluster strategy comparison](evaluation/results/v0.2.3-dev/strategies/README.md)
covers four KuaiRand-1K windows and a separate EB-NeRD diagnostic. The opt-in
wide graph with a multi-window LambdaRank model raised mean For you Recall@10
from 1.883% on stock Cluster to 3.754%, with 32.01% catalog coverage and
92.98% category diversity. The report includes the Standalone control,
paired user intervals and API throughput at fixed concurrency.

[KuaiRand-1K and EB-NeRD replay](evaluation/results/v0.2.3-dev/public/README.md)
covers all three Web Demo tabs on held-out behavior logs. The v0.2.3-dev report
compares LR, FM and LightGBM inside the full Cluster DAG and measures how channel
scaling and category diversification change the final lists. The
[three-window backtest](evaluation/results/v0.2.3-dev/rolling/README.md)
shows why the effect of event time encoding depends on the evaluation period.
The earlier
[v0.2.2 controls](evaluation/results/v0.2.2/public/README.md) used live clocks.
Compare runs with the same clock, dataset, tab and deployment mode.

| Tab | What reaches the user | Additional checks |
|---|---|---|
| For you | Complete recommendation DAG in its final order | Full lists and cards carrying model scores |
| Popular | Active popularity table after exposure filtering | Training clicks per returned card |
| New arrivals | Active new-item table after exposure filtering | Age and share published within 24 hours of the cutoff |

To try the comparison without downloading datasets, use two recorded Cluster
runs on the [synthetic startup fixture](evaluation/results/v0.2.2/tabs/README.md).

```bash
./evaluation/run.sh compare evaluation/results/v0.2.2/tabs/cluster-{1,2}.json
```

Follow the [evaluation guide](evaluation) to compare a candidate release or DAG.
Use a disposable deployment. The regular demo has already loaded the held-out clicks.

## Benchmark

The [v0.2.3 candidate report](benchmark/results/v0.2.3/README.md) compares
the same serving mode across releases, using seven levels from 8 through 256
clients. Standalone records synthetic exposure. Cluster also performs model
inference and requires a finite rank score on every returned item.

| Mode at 24 clients, 20 blocking threads | Valid QPS · v0.2.2 → v0.2.3 | Change | P99 ms · v0.2.2 → v0.2.3 |
|---|---:|---:|---:|
| Standalone | 303.27 → 312.98 | +3.2% | 116.88 → 114.93 |
| Cluster | 245.61 → 258.98 | +5.4% | 166.35 → 161.81 |

At 20 threads, invalid responses fell from 130 to zero in 56,000 timed
Standalone requests and from 168 to zero in 56,000 timed Cluster requests.
The original Cluster sweep also recorded a New node timeout and 40 HTTP
500s during warmup. The [stability retest](benchmark/results/v0.2.3/burst/stability/README.md)
tracks the fixes and the cost of additional Cluster warmup. It measures the
first 100 simultaneous requests after restart separately from sustained traffic.
Across nine final runs with no concurrent writes, all 205,500 requests returned
complete lists with no graph failures, timeouts or cancellations. These runs
include 2,700 warmup requests.

The [hour-long Cluster test](benchmark/results/v0.2.3/endurance/README.md)
returned complete ranked lists on all 554,411 timed requests with
live updates, model switches and six training runs. The slowest window's P99
was 92.52 ms at eight clients. This test used 32
blocking threads and opt-in worker settings on a shared host.

[Earlier development studies](benchmark/results/v0.2.3-dev/README.md) ·
[v0.2.2 measurements](benchmark/results/v0.2.2/README.md) ·
[v0.2.1 baseline](benchmark/results/v0.2.1/README.md)

Start a fresh sample deployment, then run the matching command. The driver increases load
until it detects a plateau, overload or a configured limit. Standalone records exposures.

```shell
./benchmark/run.sh standalone
./benchmark/run.sh cluster
```

See the [benchmark guide](benchmark) for workload details, stop conditions and how to
repeat a run around the throughput limit.

## Distribution contents

| Path | Purpose |
|---|---|
| [`release/openrec.json`](release/openrec.json) | Distribution version, component repositories, refs, and compatibility metadata |
| [`standalone`](standalone) | Minimum complete deployment and smoke acceptance |
| [`cluster`](cluster) | Distributed deployment and lifecycle acceptance suites |
| [`model`](model) | Feature catalog, validated bootstrap artifacts and bundle tools |
| [`platform`](platform) | OpenRec monitoring, Kafka and Airflow overrides for the independent data platform |
| [`autotest`](autotest) | Functional regression suites for APIs, Web Demo, console and cluster workflows |
| [`evaluation`](evaluation) | Final-list quality for For you, Popular and New arrivals by deployment mode |
| [`benchmark`](benchmark) | Item API throughput, tail latency and ranking degradation by deployment mode |
| [`data`](data) | Small committed dataset for deterministic CI and evaluation |
| [`init`](init) | Redis and Elasticsearch data/recall loader |
| [`web`](web) | Interactive recommendation and feedback demo |
| [`scripts`](scripts) | Component checkout, policy validation, and release assembly |
| [`docs`](docs) | Architecture, versioning, release, and CI documentation |

## Raw-data initialization

Both modes accept `OPENREC_DATA_DIR` and `OPENREC_MODEL_ROOT`. Missing or stale
model bundles are rebuilt from raw CSVs before import. Mode-specific initialization
lives in each mode’s `init.sh`, with a shared Java storage loader. See
[initialization inputs, reuse rules, and existing-data behavior](docs/initialization.md).

See the [tool directory guide](scripts/README.md) for initialization, runtime checks, CI, and release commands.

### Local source regression with existing images

Use `./standalone/start.sh --reuse-images` or `./cluster/start.sh --reuse-images`
when compatible application and infrastructure images already exist locally. This mode compiles
current Java services and frontend assets, mounts Python sources, and refreshes the Spark algorithm
ZIP. It never builds or pulls images; missing images cause startup to fail. Node.js/npm are needed
for the local frontend build. Dependency or Dockerfile changes require an explicit image rebuild.
The [autotest runner](autotest) uses this mode by default for `--start` and `--restart`.
Pass `--build-images` to build images during startup.

## Feature and model lifecycle

The [model module](model) owns the canonical feature catalog and the default rank and recall
bundle. rec-algorithm and data-processor carry validated copies of the feature definitions.
Both modes generate missing artifacts locally. Stable releases starting with v0.2.2 also offer
an optional CPU bundle via `python3 model/bundle.py download` after component checkout.
Runtime training versions stay in the shared model artifact volume.
rec-console selects supported LR/FM/LightGBM feature subsets and triggers Airflow. rec-algorithm prepares
samples with Spark and trains/evaluates in an isolated offline process. rank-engine only loads
published versions and performs online inference. Training never automatically publishes.

Feature implementation and backfills remain engineering tasks. See the
[cluster model lifecycle guide](cluster/README.md#rank-model-lifecycle-acceptance) for
independent training/publication, coordinated component upgrades and local-image validation.

## End-to-end CI

```mermaid
flowchart LR
    PR[Pull request or branch push] --> Quality[Policy · syntax · Compose]
    Quality --> Build[Cross-repository build and tests]
    Main[Matching push, schedule or manual dispatch] --> Standalone[Standalone E2E]
    Schedule[Schedule or manual dispatch] --> Cluster[Cluster startup E2E on GitHub-hosted runner]
    Tag[Version tag] --> Bundle[Validated release bundle + checksums]
```

| Workflow | Trigger | Runner | Coverage |
|---|---|---|---|
| `quality.yml` | Pull request or push to master or release branches | GitHub-hosted | Manifest, links, generated files, shell, Python DAGs, benchmark, evaluation, Compose, Java build/tests, Python/Flink/Spark feature parity |
| `standalone-e2e.yml` | Selected paths on master or release branches, schedule, manual | GitHub-hosted | Complete standalone startup and recommendation acceptance |
| `cluster-e2e.yml` | Schedule and manual | GitHub-hosted | Cluster startup, platform smoke, feature parity, warmup, recall diagnostics, ranked recommendations, Kafka ingestion |
| `release.yml` | `v*` tag | GitHub-hosted | Version consistency, source and model archives, SHA-256 checksums, GitHub Release |

Cluster CI runs on a GitHub-hosted runner with constrained JVM heaps, reduced parallelism, and an
explicit disk-space cleanup step. It runs on a schedule or by manual dispatch. It starts Kafka, HDFS, Hive, HBase, Spark, Flink, Airflow,
Redis, Elasticsearch, monitoring, and all OpenRec applications together. Resource assumptions and
failure diagnostics are documented in [CI](docs/ci.md).

Quality tests the [autotest runner](autotest) and collects both modes without starting services.
The cluster workflow covers startup acceptance. Run the full regression on a dedicated test host.

## Versioning and releases

The distribution version is stored in [`VERSION`](VERSION). Component repositories may
release independently, but an OpenRec distribution release is valid only when every ref in
`release/openrec.json` is immutable and all required E2E checks pass.

See [versioning](docs/versioning.md) for compatibility rules and [releasing](docs/releasing.md) for
the release checklist. Production automation should use a version tag or commit digest.

## Contributing and support

[Introduce your project](https://github.com/orgs/open-rec/discussions/13), [ask a question](https://github.com/open-rec/openrec/discussions/categories/q-a),
[propose an idea](https://github.com/open-rec/openrec/discussions/categories/ideas) or
[share what you built](https://github.com/open-rec/openrec/discussions/categories/show-and-tell).
English and Chinese are welcome.

For a reproducible installation or cross-component bug, [open an issue](https://github.com/open-rec/openrec/issues/new/choose).
The [support directory](https://github.com/open-rec/.github/blob/master/SUPPORT.md) lists the
tracker for each component. Share only sanitized examples and logs.

[Contributing](https://github.com/open-rec/.github/blob/master/CONTRIBUTING.md) · [Code of conduct](https://github.com/open-rec/.github/blob/master/CODE_OF_CONDUCT.md) · [Security policy](https://github.com/open-rec/.github/blob/master/SECURITY.md)

## License

This distribution is licensed under the [Apache License 2.0](LICENSE). Included component and
third-party artifacts retain their respective licenses.
