# Contribute to OpenRec

[OpenRec](../README.md)

## Distribution contents

| Path | Purpose |
|---|---|
| [`release/openrec.json`](../release/openrec.json) | Distribution version, component repositories, refs, and compatibility metadata |
| [`standalone`](../standalone) | Minimum complete deployment and smoke acceptance |
| [`cluster`](../cluster) | Distributed deployment and lifecycle acceptance suites |
| [`model`](../model) | Feature catalog, validated bootstrap artifacts and bundle tools |
| [`platform`](../platform) | OpenRec monitoring, Kafka and Airflow overrides for the independent data platform |
| [`autotest`](../autotest) | Functional regression suites for APIs, Web Demo, console and cluster workflows |
| [`evaluation`](../evaluation) | Final-list quality for For you, Popular and New arrivals by deployment mode |
| [`benchmark`](../benchmark) | Item API throughput, tail latency and ranking degradation by deployment mode |
| [`data`](../data) | Small committed dataset for deterministic CI and evaluation |
| [`init`](../init) | Redis and Elasticsearch data/recall loader |
| [`web`](../web) | Interactive recommendation and feedback demo |
| [`scripts`](../scripts) | Component checkout, policy validation, and release assembly |
| [`docs`](../docs) | Architecture, versioning, release, and CI documentation |

## End-to-end CI

```mermaid
flowchart LR
    PR[Pull request or branch push] --> Quality[Policy · syntax · Compose]
    Quality --> Build[Cross-repository build and tests]
    Main[Matching push, schedule or manual dispatch] --> Standalone[Standalone E2E]
    Schedule[Schedule or manual dispatch] --> Cluster[Cluster startup E2E on GitHub-hosted runner]
    Tag[Version tag] --> Bundle[Validated release bundle + checksums]
    Bundle --> Verify[Verify organization and experiment lock] --> Publish[GitHub Release]
```

| Workflow | Trigger | Runner | Coverage |
|---|---|---|---|
| `quality.yml` | Pull request or push to master or release branches | GitHub-hosted | Manifest, links, generated files, shell, Python DAGs, benchmark, evaluation, Compose, Java build/tests, Python/Flink/Spark feature parity |
| `standalone-e2e.yml` | Selected paths on master or release branches, schedule, manual | GitHub-hosted | Complete standalone startup and recommendation acceptance |
| `cluster-e2e.yml` | Schedule and manual | GitHub-hosted | Cluster startup, platform smoke, feature parity, warmup, recall diagnostics, ranked recommendations, Kafka ingestion |
| `release.yml` | `v*` tag | GitHub-hosted | Version consistency, source and model archives, SHA-256 checksums, organization checks, GitHub Release |

Cluster CI runs on a GitHub-hosted runner with constrained JVM heaps, reduced parallelism, and an
explicit disk-space cleanup step. It runs on a schedule or by manual dispatch. It starts Kafka, HDFS, Hive, HBase, Spark, Flink, Airflow,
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
