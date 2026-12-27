# OpenRec v0.2.2 validation

## Release checks

The [manifest](openrec.json) and [component list](COMPONENTS.md) identify the
source set. Match each result to its commit in the release branch. The following
links point to live GitHub records, including retries and any failed attempts.

| Check | Scope |
|---|---|
| [Quality](https://github.com/open-rec/openrec/actions/workflows/quality.yml?query=branch%3Arelease%2F0.2.2) | Distribution policy, shell and Compose checks, Autotest plans, benchmark tests, Java integration and feature parity |
| [Standalone E2E](https://github.com/open-rec/openrec/actions/workflows/standalone-e2e.yml?query=branch%3Arelease%2F0.2.2) | Clean startup, sample loading, recommendation readiness and Web Demo |
| [Cluster E2E](https://github.com/open-rec/openrec/actions/workflows/cluster-e2e.yml?query=branch%3Arelease%2F0.2.2) | Distributed startup, platform health, feature parity, ranked responses and Kafka ingestion |
| [Release](https://github.com/open-rec/openrec/actions/workflows/release.yml?query=branch%3Av0.2.2) | Source archive, fresh CPU model build, installation into an empty directory and checksums |

CI uses relaxed startup deadlines on shared runners. See the [CI guide](../docs/ci.md)
for resource overrides. The startup workflows cover a subset of the [full regression
suites](../autotest). They do not measure throughput.

## Local evidence and reproducibility

On 2026-12-27 the development build passed 69 distribution tests, 14 benchmark
tests and 27 Autotest runner tests. On JDK 21, 181 rec-server tests passed and
three environment-dependent tests were skipped. Isolated Docker checks returned
12 items and 12 users in each mode. These checks preceded the final version
and artifact filename changes.

Run the following from the distribution root after component checkout.

```bash
python3 scripts/release/validate_distribution.py --require-immutable
./scripts/ci/validate.sh
python3 -m unittest discover -s scripts/tests
python3 -m unittest discover -s benchmark
./scripts/ci/build-components.sh
```

The [measurement report](../benchmark/results/v0.2.2/README.md) records fixture
hashes, serving revisions, repeat sweeps, warmup failures and the 256-client
incident. Preserve the recorded development version in those measurements.
The [v0.2.1 validation record](https://github.com/open-rec/openrec/blob/v0.2.1/release/VALIDATION.md)
covers an earlier deployment.
