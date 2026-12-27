# OpenRec Distribution

[v0.2.1 release notes](RELEASE_NOTES.md) · [Changelog](CHANGELOG.md)

[![Quality](https://github.com/open-rec/openrec/actions/workflows/quality.yml/badge.svg)](https://github.com/open-rec/openrec/actions/workflows/quality.yml)
[![Standalone E2E](https://github.com/open-rec/openrec/actions/workflows/standalone-e2e.yml/badge.svg)](https://github.com/open-rec/openrec/actions/workflows/standalone-e2e.yml)
[![Cluster E2E](https://github.com/open-rec/openrec/actions/workflows/cluster-e2e.yml/badge.svg)](https://github.com/open-rec/openrec/actions/workflows/cluster-e2e.yml)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)

This repository is the **distribution and compatibility authority** for OpenRec. It assembles the
independently developed OpenRec components into versioned standalone and cluster deployments,
provides a reproducible sample dataset and Web Demo, and owns cross-repository end-to-end CI.

[Quick start](#quick-start) · [Deployment modes](#deployment-modes) ·
[Autotest](#autotest) · [Benchmark](#benchmark) ·
[Architecture](docs/architecture.md) · [Versioning](docs/versioning.md) ·
[Releasing](docs/releasing.md) · [Organization overview](https://github.com/open-rec)

> OpenRec v0.2.1 is a source release with immutable component commits.
> The supplied cluster Compose is an integration/reference
> topology and requires security and HA work before production use.

## Java migration prerequisites

rec-server and web use JDK 21 / Spring Boot 4.1.1; data-processor uses JDK 21 with Spark 4.0.4
and Flink 2.2.1. SDK, init and all shared rec-server modules also target Java 21. Install JDK 21
before invoking the source-build scripts:

```bash
export OPENREC_JAVA21_HOME=/path/to/jdk-21
```

The scripts and GitHub Actions use only Java 21 for every Java component. `JAVA_HOME` pointing
to JDK 21 also works without an explicit `OPENREC_JAVA21_HOME`. The rec-server Dockerfile independently
builds and runs on Java 21. The companion commits are recorded in `release/openrec.json`. Publish those component commits
before publishing this distribution commit so a fresh checkout can resolve the manifest.

See [recommendation readiness](docs/recommendation-readiness.md) for startup warmup, traffic admission
and the required companion versions.

## What this repository guarantees

- `release/openrec.json` records the exact component refs composing this distribution.
- Pull requests validate repository policy, DAG syntax, shell, Compose, and cross-repository Java
  compatibility.
- Standalone E2E starts real Redis, Elasticsearch, rec-server, rec-console, and the Web Demo, imports
  sample data, and executes a real recommendation request.
- Cluster E2E runs the full startup path, infrastructure smoke, Kafka/Spark/Redis feature parity,
  recommendation warmup, recall-node diagnostics, ranked recommendations and Kafka ingestion.
  The separate `cluster/verify_*.sh` flows cover deeper persistence, recall publication,
  analytics, deletion, model lifecycle and rollback acceptance.
- Release tags package the manifest, deployment definitions, documentation, sample data, and
  checksums as one immutable distribution bundle.

The component repositories remain the source of their application images and libraries. This
repository defines which component versions are known to work together.

## Feature and model lifecycle

The [model module](model) owns the canonical feature catalog and the default rank and recall
bundle. rec-algorithm and data-processor carry validated copies of the feature definitions.
Both modes generate missing artifacts locally. Stable releases starting with v0.2.2 also offer
an optional CPU bundle via `python3 model/bundle.py download` after component checkout.
Runtime training versions stay in the shared model artifact volume.
rec-console selects supported LR/FM/LightGBM feature subsets and triggers Airflow; rec-algorithm prepares
samples with Spark and trains/evaluates in an isolated offline process. rank-engine only loads
published versions and performs online inference. Training never automatically publishes.

Feature implementation and backfills remain engineering tasks. See the
[cluster model lifecycle guide](cluster/README.md#rank-model-lifecycle-acceptance) for
independent training/publication, coordinated component upgrades and local-image validation.

## Quick start

### 1. Clone the distribution and components

```shell
git clone https://github.com/open-rec/openrec.git openrec
cd openrec
./scripts/release/checkout-components.sh
```

The checkout script creates the required sibling layout and checks out the refs in the release
manifest:

```text
openrec/
├── openrec/
│   ├── model/
│   └── platform/
├── bigdata-platform/
├── data-processor/
├── rank-engine/
├── rec-algorithm/
├── rec-console/
├── rec-server/
└── sdk/
```

Pass a destination to create the workspace somewhere else:

```shell
./scripts/release/checkout-components.sh /opt/openrec
```

### 2. Start standalone

```shell
./standalone/start.sh
```

The command builds current component sources in an isolated runtime directory, starts the serving
infrastructure and applications, imports the bundled dataset, verifies the configured serving DAG,
and starts the Web Demo.

| Service | URL |
|---|---|
| Web Demo | http://127.0.0.1:12345 |
| OpenRec Console | http://127.0.0.1:8095 |
| Recommendation API | http://127.0.0.1:13579 |
| Grafana | http://127.0.0.1:3000 |

Stop the applications while retaining infrastructure data, or remove the complete standalone
runtime:

```shell
./standalone/stop.sh
./standalone/stop.sh --with-storage
```

Sample credentials and published ports are intended only for an isolated development machine.
Review the [standalone guide](standalone) before sharing the deployment on a network.

## Deployment modes

| Concern | Standalone | Cluster |
|---|---|---|
| Primary use | Evaluation, development, small-to-medium integration | Distributed integration and production reference architecture |
| Ingestion | Direct Redis write | Versioned Kafka mutations |
| Historical storage | Bundled source data | HBase and partitioned Hive/HDFS data |
| Processing | Local loader and algorithms | Spark/Flink streaming and Spark batch jobs |
| Recall release | Local import to Elasticsearch aliases | Airflow + Spark + rec-console validation and activation |
| Ranking | Bypass supported | Trained, evaluated, versioned rank models |
| Control plane | Monitoring, entities, serving graph | Full graph, recall, Airflow, analytics, model, and experiment operations |
| Required host resources | Developer workstation | Dedicated integration host or CI runner |

Start cluster only on a host sized for the complete data platform:

```shell
./cluster/start.sh
./cluster/verify_daily_recall.sh
./cluster/verify_entity_delete.sh
./cluster/verify_data_analytics.sh
./cluster/verify_rank_model.sh
```

See the [cluster guide](cluster) for prerequisites, startup ownership, endpoints, failure
diagnosis, and shutdown behavior.
For the local image/mirror configuration, start cluster with `./cluster/start.sh --local`.
Standalone startup does not need this flag.
Sample recall imports reserve the `r000` prefix; scheduled daily publications start at `r001`.
This keeps same-day fixture indexes separate from immutable offline releases.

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

## Benchmark

Compare **v0.2.1 → v0.2.2-dev** within each deployment mode. Standalone retrieves
and filters candidates, applies list rules and records synthetic exposures. Cluster
also calls a CPU ranking service and combines model and recall scores. It supports
client feedback, streaming updates and scheduled model releases. Lower throughput
is expected when a request includes online ranking. Cluster responses count toward
valid QPS only when every result has a finite rank score.

We tested the bundled data at the best qualifying [v0.2.1](benchmark/results/v0.2.1/README.md)
loads of 24 Standalone and 16 Cluster clients, plus the adjacent Standalone loads.
This table uses the first 8,000-request sweep at each level. A percentage requires
at least 99% valid responses in both versions.

| Mode | Clients | Valid QPS | Change | Valid responses / 8,000 | P99 (ms) |
|---|---:|---:|---:|---:|---:|
| Standalone | 16 | 254.96 → 374.87 | +47.0% | 7,964 → 7,998 | 95.75 → 60.16 |
| Standalone | 24 | 265.52 → 419.12 | +57.8% | 7,998 → 8,000 | 112.14 → 82.47 |
| Standalone | 32 | 260.94 → 416.02 | +59.4% | 7,954 → 8,000 | 169.87 → 108.02 |
| Cluster | 16 | 129.30 → 265.91 | +105.7% | 7,982 → 7,941 | 231.99 → 177.07 |

At 24 Standalone clients, P99 was 82.47 ms in the first sweep and 82.60 ms
in the repeat. Another 48,000 requests at that load were 99.973% valid.
All five levels from 16 through 128 passed 99% twice. At 256, the extended
sweep fell to 86.61% valid during a burst of timeouts in nodes that read Redis.
Three follow-up runs at 256 clients passed 99%, so reliability at that
load needs further investigation.

The [full report](benchmark/results/v0.2.2/README.md) includes the earlier build,
diagnostic runs and deployment details. The measurements used isolated online
services on a shared host without concurrent training or streaming. The Cluster
numbers predate the Standalone stability update.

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
| [`benchmark`](benchmark) | Item API throughput, tail latency and ranking degradation by deployment mode |
| [`data`](data) | Small committed dataset for deterministic CI and evaluation |
| [`init`](init) | Redis and Elasticsearch data/recall loader |
| [`web`](web) | Interactive recommendation and feedback demo |
| [`scripts`](scripts) | Component checkout, policy validation, and release assembly |
| [`docs`](docs) | Architecture, versioning, release, and CI documentation |

## End-to-end CI

```mermaid
flowchart LR
    PR[Pull request] --> Quality[Policy · syntax · Compose]
    Quality --> Build[Cross-repository build and tests]
    Build --> Standalone[Standalone E2E]
    Main[Default branch or schedule] --> Standalone
    Schedule[Schedule or manual dispatch] --> Cluster[Cluster startup E2E on GitHub-hosted runner]
    Tag[Version tag] --> Bundle[Validated release bundle + checksums]
```

| Workflow | Trigger | Runner | Coverage |
|---|---|---|---|
| `quality.yml` | Pull request and push | GitHub-hosted | Manifest, links, generated files, shell, Python DAGs, Compose, Java build/tests, Python/Flink/Spark feature parity |
| `standalone-e2e.yml` | Main changes, schedule, manual | GitHub-hosted | Complete standalone startup and recommendation acceptance |
| `cluster-e2e.yml` | Schedule and manual | GitHub-hosted | Cluster startup, platform smoke, feature parity, warmup, recall diagnostics, ranked recommendations, Kafka ingestion |
| `release.yml` | `v*` tag | GitHub-hosted | Version consistency, distribution archive, SHA-256 checksums, GitHub Release |

Cluster CI runs on a GitHub-hosted runner with constrained JVM heaps, reduced parallelism, and an
explicit disk-space cleanup step. It is scheduled and manually dispatchable rather than a required
check on every pull request because it starts Kafka, HDFS, Hive, HBase, Spark, Flink, Airflow,
Redis, Elasticsearch, monitoring, and all OpenRec applications together. Resource assumptions and
failure diagnostics are documented in [CI](docs/ci.md).

Quality CI tests the [autotest runner](autotest) and collects both modes without starting services.
The cluster workflow covers startup acceptance. Run the full regression on a dedicated test host.

## Versioning and releases

The distribution version is stored in [`VERSION`](VERSION). Component repositories may
release independently, but an OpenRec distribution release is valid only when every ref in
`release/openrec.json` is immutable and all required E2E checks pass.

See [versioning](docs/versioning.md) for compatibility rules and [releasing](docs/releasing.md) for
the release checklist. Production automation must consume a version tag or commit digest rather
than `master` or `latest`.

## Contributing and support

Use this repository for installation, distribution, release, and cross-component issues. File
component-local defects in the repository that owns the code. Contributions follow the shared
[OpenRec contribution guide](https://github.com/open-rec/.github/blob/master/CONTRIBUTING.md),
[Code of Conduct](https://github.com/open-rec/.github/blob/master/CODE_OF_CONDUCT.md), and
[Security Policy](https://github.com/open-rec/.github/blob/master/SECURITY.md).

## License

This distribution is licensed under the [Apache License 2.0](LICENSE). Included component and
third-party artifacts retain their respective licenses.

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
