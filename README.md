# OpenRec

[![Quality](https://github.com/open-rec/openrec/actions/workflows/quality.yml/badge.svg)](https://github.com/open-rec/openrec/actions/workflows/quality.yml)
[![Standalone E2E](https://github.com/open-rec/openrec/actions/workflows/standalone-e2e.yml/badge.svg)](https://github.com/open-rec/openrec/actions/workflows/standalone-e2e.yml)
[![Cluster E2E](https://github.com/open-rec/openrec/actions/workflows/cluster-e2e.yml/badge.svg)](https://github.com/open-rec/openrec/actions/workflows/cluster-e2e.yml)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)

OpenRec is an open-source recommender system for **items and users**. Start with sample
recommendations on one machine. Send feedback, inspect the candidates each retrieval method
supplies, then use the same API with streaming features and trained ranking models in a cluster.

[Quick start](#quick-start) · [First request](docs/first-request.md) · [Architecture](docs/architecture.md) · [Releases](https://github.com/open-rec/openrec/releases) · [简体中文](https://github.com/open-rec/.github/blob/master/profile/README.zh-CN.md)

## Quick start

Start in an empty directory on Linux x86-64 with Docker Engine, Compose v2.20+,
Bash, Python 3.10+, curl, tar, gzip and GNU coreutils. The
[workspace](docs/workspace.md) includes the Java applications and sample model.
Docker builds the services from the included sources. The first run downloads
base images and dependencies. Later runs reuse Docker’s build cache.

<!-- openrec:release -->
```bash
name=openrec-workspace-0.2.8
base=https://github.com/open-rec/openrec/releases/download/v0.2.8
curl -fLO "$base/$name.tar.gz" &&
  curl -fLO "$base/$name.sha256" &&
  sha256sum --check "$name.sha256" &&
  tar -xzf "$name.tar.gz" &&
  cd "$name" &&
  ./start.sh standalone
```

**[v0.2.8](https://github.com/open-rec/openrec/releases/tag/v0.2.8)** · [Validation](https://github.com/open-rec/openrec/blob/v0.2.8/release/VALIDATION.md)

Try Standalone or Cluster from one workspace with prebuilt applications and a sample model. Check the host before startup and explore the Web Demo and console in English or Simplified Chinese.
<!-- /openrec:release -->

Open the [Web Demo](http://127.0.0.1:12345), select a user and open an item.
Inspect the graph in the [console](http://127.0.0.1:8095) or
[send your first request](docs/first-request.md#send-a-recommendation-request).

From the extracted workspace, run `./stop.sh standalone --with-storage` to
stop the demo and retain the data. Run `./doctor.sh cluster` to check the host
before `./start.sh cluster`. For a source build, see [deployment commands](deploy).

Use a trusted development network for the sample ports and credentials.

## Deployment modes

| Mode | Feedback and retrieval | Ranking |
|---|---|---|
| [Standalone](deploy/standalone) | Redis writes and Elasticsearch snapshots | Bypassed by default |
| [Cluster](deploy/cluster) | Kafka ingestion, streaming features and scheduled retrieval jobs | LR, FM or LightGBM |

[Choose a mode](docs/deployment.md) before switching deployments on the same host.
[Run an online A/B experiment](docs/online-experiments.md) and verify feedback attribution.

## Verify a deployment

| Goal | Guide |
|---|---|
| Check serving, the UI and rollback | [Autotest](autotest) · [Readiness](docs/recommendation-readiness.md) |
| Run two application replicas and test failover | [Availability and recovery](docs/reliability.md) |
| Compare complete ranked lists on public datasets | [Evaluation](evaluation) · [Quality studies](docs/validation.md#evaluation) |
| Find saturation and compare releases within a mode | [Benchmark](benchmark) · [Performance reports](docs/validation.md#benchmark) |
| Supply your own inputs | [Initialization](docs/initialization.md) · [Feature catalog and models](model) |

[Component revisions](release/COMPONENTS.md) · [Release notes](RELEASE_NOTES.md) · [Contributing](docs/contributing.md) · [Discussions](https://github.com/orgs/open-rec/discussions) · [Apache 2.0](LICENSE)
