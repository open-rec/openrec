# OpenRec

[![Quality](https://github.com/open-rec/openrec/actions/workflows/quality.yml/badge.svg)](https://github.com/open-rec/openrec/actions/workflows/quality.yml)
[![Standalone E2E](https://github.com/open-rec/openrec/actions/workflows/standalone-e2e.yml/badge.svg)](https://github.com/open-rec/openrec/actions/workflows/standalone-e2e.yml)
[![Cluster E2E](https://github.com/open-rec/openrec/actions/workflows/cluster-e2e.yml/badge.svg)](https://github.com/open-rec/openrec/actions/workflows/cluster-e2e.yml)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)

OpenRec is an open-source recommender system for **items and users**. Start with a movie
recommendation on one machine. Send feedback, inspect the candidates each retrieval method
supplies, then use the same API with streaming features and trained ranking models in a cluster.

[Quick start](#quick-start) · [First request](#send-a-recommendation-request) · [Deployment modes](#deployment-modes) · [Architecture](docs/architecture.md) · [Discussions](https://github.com/orgs/open-rec/discussions) · [简体中文](https://github.com/open-rec/.github/blob/master/profile/README.zh-CN.md)

## Quick start

Use a fresh directory on a Linux development machine with Git, Bash, Docker Compose v2,
JDK 21, Maven 3.9+, Python 3, curl and rsync. The demo runs on CPU. If you have several JDKs,
point `OPENREC_JAVA21_HOME` or `JAVA_HOME` at JDK 21.

```bash
git clone --branch v0.2.1 --depth 1 https://github.com/open-rec/openrec.git openrec-workspace/openrec
cd openrec-workspace/openrec
./scripts/release/checkout-components.sh
./standalone/start.sh
```

The checkout script places seven components next to the distribution at the exact revisions in
[the v0.2.1 manifest](https://github.com/open-rec/openrec/blob/v0.2.1/release/openrec.json).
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
| Ingestion | Direct Redis write | Versioned Kafka mutations |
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

## What was verified in v0.2.1

The [release validation report](https://github.com/open-rec/openrec/blob/v0.2.1/release/VALIDATION.md)
records local Docker checks on the release candidate. Standalone passed 43 functional cases.
Cluster passed 66 functional cases and five additional distribution checks, including model
publication and rollback. These counts describe functional coverage.

[Release notes](RELEASE_NOTES.md) · [Component revisions](release/COMPONENTS.md) · [Changelog](CHANGELOG.md) · [Releases](https://github.com/open-rec/openrec/releases)

## Distribution contents

| Path | Purpose |
|---|---|
| [`release/openrec.json`](release/openrec.json) | Distribution version, component repositories, refs, and compatibility metadata |
| [`standalone`](standalone) | Minimum complete deployment and smoke acceptance |
| [`cluster`](cluster) | Distributed deployment and lifecycle acceptance suites |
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
ZIP. It never builds or pulls images. Missing images cause startup to fail. Node.js/npm are needed
for the local frontend build. Dependency or Dockerfile changes require an explicit image rebuild.
The sibling `auto-test` runner uses this mode by default for `--start` and `--restart`.
Its `--build-images` flag opts into the regular image-building startup path.

## Feature and model lifecycle

The canonical global feature definitions live in [model/feature/catalog](https://github.com/open-rec/model/tree/master/feature/catalog).
rec-algorithm and data-processor carry validated copies. The model repository also holds generated bootstrap
artifacts. Runtime training versions are stored separately in the shared model artifact volume.
rec-console selects supported LR/FM/LightGBM feature subsets and triggers Airflow.
rec-algorithm prepares samples with Spark and trains/evaluates in an isolated offline process. rank-engine only loads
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
| `quality.yml` | Pull request or push to master or release branches | GitHub-hosted | Manifest, links, generated files, shell, Python DAGs, Compose, Java build/tests, Python/Flink/Spark feature parity |
| `standalone-e2e.yml` | Selected paths on master or release branches, schedule, manual | GitHub-hosted | Complete standalone startup and recommendation acceptance |
| `cluster-e2e.yml` | Schedule and manual | GitHub-hosted | Cluster startup, platform smoke, feature parity, warmup, recall diagnostics, ranked recommendations, Kafka ingestion |
| `release.yml` | `v*` tag | GitHub-hosted | Version consistency, distribution archive, SHA-256 checksums, GitHub Release |

Cluster CI runs on a GitHub-hosted runner with constrained JVM heaps, reduced parallelism, and an
explicit disk-space cleanup step. It runs on a schedule or by manual dispatch. It starts Kafka, HDFS, Hive, HBase, Spark, Flink, Airflow,
Redis, Elasticsearch, monitoring, and all OpenRec applications together. Resource assumptions and
failure diagnostics are documented in [CI](docs/ci.md).

The cluster workflow does not run every `verify_*.sh` lifecycle check. For the registered full
regression, use the sibling [auto-test](https://github.com/open-rec/auto-test) runner. Its cluster
`full` suite adds deletion, analytics, daily recall and model lifecycle checks plus API and browser
coverage. Its standalone suite verifies the capabilities supported in that mode.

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
