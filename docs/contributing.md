# Contribute to OpenRec

[OpenRec](../README.md)

## Distribution contents

| Path | Purpose |
|---|---|
| [`release/openrec.json`](../release/openrec.json) | Distribution version, component repositories, refs, and compatibility metadata |
| [`standalone`](../deploy/standalone) | Minimum complete deployment and smoke acceptance |
| [`cluster`](../deploy/cluster) | Distributed deployment and lifecycle acceptance suites |
| [`model`](../model) | Feature catalog, validated bootstrap artifacts and bundle tools |
| [`platform`](../deploy/platform) | OpenRec monitoring, Kafka and Airflow overrides for the independent data platform |
| [`autotest`](../autotest) | Functional regression suites for APIs, Web Demo, console and cluster workflows |
| [`evaluation`](../evaluation) | Final-list quality for For you, Popular and New arrivals by deployment mode |
| [`benchmark`](../benchmark) | Item API throughput, tail latency and ranking degradation by deployment mode |
| [`data`](../data) | Small committed dataset for deterministic CI and evaluation |
| [`init`](../init) | Redis and Elasticsearch data/recall loader |
| [`web`](../web) | Interactive recommendation and feedback demo |
| [`scripts`](../scripts) | Component checkout, policy validation, and release assembly |
| [`docs`](.) | Architecture, versioning, release, and CI documentation |

## End-to-end CI

```mermaid
flowchart LR
    PR[Pull request or release branch push] --> Quality[Autotest · distribution · Java and feature parity]
    E2E[Release branch push or full E2E dispatch] --> Workspace[CPU model and workspace]
    Workspace --> Images[Five parallel image groups]
    Images --> Standalone[Standalone E2E]
    Images --> Cluster[Cluster E2E]
    Tag[Version tag] --> Verify[Check commit, organization and artifacts]
    Quality --> Verify
    Standalone --> Verify
    Cluster --> Verify
    Verify --> Publish[Versioned images and GitHub Release]
```

| Workflow | Trigger | Runner | Coverage |
|---|---|---|---|
| `quality.yml` | Pull request or release branch push | GitHub-hosted | Manifest, links, generated files, shell, Python DAGs, benchmark, evaluation, Compose, Java build/tests, Python/Flink/Spark feature parity |
| `e2e.yml` | Release branch push, manual | GitHub-hosted | Assemble one workspace and verify both launchers against the same images |
| `standalone-e2e.yml` | Schedule, manual | GitHub-hosted | Complete standalone startup and recommendation acceptance |
| `cluster-e2e.yml` | Schedule, manual | GitHub-hosted | Cluster startup, platform smoke, feature parity, warmup, recall diagnostics, ranked recommendations, Kafka ingestion |
| `release.yml` | `v*` tag | GitHub-hosted | Verify the candidate, publish images, source, workspace, model and checksums |

Cluster CI runs on a GitHub-hosted runner with constrained JVM heaps, reduced parallelism, and an
explicit disk-space cleanup step. It runs on release branch pushes, on a schedule or by manual dispatch. It starts Kafka, HDFS, Hive, HBase, Spark, Flink, Airflow,
Redis, Elasticsearch, monitoring, and all OpenRec applications together. Resource assumptions and
failure diagnostics are documented in [CI](ci.md).

Quality tests the [autotest runner](../autotest) and collects both modes without starting services.
The cluster workflow covers startup acceptance. Run the full regression on a dedicated test host.

## Versioning and releases

The distribution version is stored in [`VERSION`](../VERSION). Component repositories may
release independently, but an OpenRec distribution release is valid only when every ref in
`release/openrec.json` is immutable and all required E2E checks pass.

See [versioning](versioning.md) for compatibility rules and [releasing](releasing.md) for
the release checklist. See the [v0.2.4 highlights](release-0.2.4.md) for the Airflow and startup changes. Production automation should use a version tag or commit digest.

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

This distribution is licensed under the [Apache License 2.0](../LICENSE). Included component and
third-party artifacts retain their respective licenses.
