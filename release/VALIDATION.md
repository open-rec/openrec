# OpenRec v0.2.1 validation

Local checks on 2026-12-26 used isolated build directories, JDK 21 and offline Maven 3.9.9.
The [component commits](COMPONENTS.md) include subsequent release metadata, CI pins
and a console dependency refresh. The local results below describe the release candidate.
The SDK's Python 3.9 job uses Ubuntu 24.04 to retain minimum-version coverage.
[SDK CI](https://github.com/open-rec/sdk/actions/runs/51934612514) passed after this change.
The CPU rank-engine suite used the pinned NumPy 2.3.5, pandas 2.3.3 and scikit-learn 1.7.2
versions. Spark ran locally for unit tests and on the Docker cluster for acceptance.

| Scope | Command | Passed | Skipped |
|---|---|---:|---:|
| rec-server, four modules | `mvn clean install` | 175 | 3 |
| data-processor, shared core, Flink and Spark | `mvn clean verify` | 34 | 0 |
| sdk/java-client | `mvn clean install` | 7 | 0 |
| openrec/init | `mvn clean verify` | 14 | 1 |
| openrec/web | `mvn clean verify` | 3 | 0 |
| rec-algorithm | `python -m pytest -q test` | 191 | 0 |
| rank-engine | `python -m pytest -q test` | 132 | 10 |
| rec-console | `python -m pytest -q test` | 78 | 1 |
| sdk/python-client | `python3 -B -m unittest discover -s tests -q` | 7 | 0 |
| Distribution | `python3 -B -m unittest discover -s scripts/tests -q` | 57 | 0 |
| Auxiliary auto-test framework | `python -m pytest -q tests` | 22 | 0 |
| **Total excluding Go and nested subtests** | | **720** | **15** |

The Go 1.20.14 SDK suite (`go test ./...`), console production build (`npm run build`),
algorithm wheel build, default bundle verification and Compose configuration checks passed.
The model catalog validator checked 264 canonical features and 92 fitted references.
`publish_catalog.py --check` confirmed the packaged copies. The distribution checks include
`scripts/ci/validate.sh`, `scripts/ci/verify_sdk_feature_contract.py`,
`scripts/ci/verify_rank_feature_contract.py` and the immutable manifest validator.

## Fault and compatibility coverage

- Real WebFlux servers in both profiles rejected ambiguous commands and invalid batch tails
  with HTTP 400 and no calls to mocked Redis or Kafka. Omitted commands still inserted.
- Default user graph tests exercised top-one order, unranked fallback and a real zero.
  The engine HTTP tests checked active model metadata for both targets.
- Local Spark covered both input orders for simultaneous deletion and same-second recreation.
  Both streaming adapters tested a normal event following invalid and future records.
- Elasticsearch substitutes exercised multi-scene failure, identical retries and bootstrap
  count mismatch. A local HTTP stub verified the Java client's alias request.
- Console tests covered lost responses, failed state writes, concurrent activation, restart
  and retry. DAG contract tests also run without Airflow.

## Local Docker acceptance on 2026-12-26

Both deployment modes ran current source using `--reuse-images`. The test used a dedicated
network, volumes, Compose project and container names, and loopback ports. Host scripts and
the test client used matching overrides. The graph node floor was 1000 ms and the request
budget was 10000 ms. These are functional checks. Production latency was not measured.

- Standalone startup, smoke and 43 functional cases passed (14 API, 12 Web Demo and
  17 Chromium). The other 23 cases require the cluster. Invalid bootstrap vectors left
  the active alias and all 3334 documents unchanged and removed the draft.
- The cluster started with the same isolated storage. Airflow completed all 13 bootstrap
  tasks. The full suite used two additional scenes of Hive input through the public API
  (96 sample items and 290 clicks). The third scene retained its bootstrap sequence index.
- Entity deletion, feature parity and business analytics passed. Nonfinite event values
  contributed zero, future data was excluded and the next event updated the snapshot.
  Same-second mutations in both orders gave matching Redis and search results, including
  deletion on a millisecond tie.
- Real Elasticsearch and local Spark passed two-scene retry, rejection of changed input,
  count mismatch cleanup and publication after failure. The scheduled item DAG published
  seven tables and verified online recall. Manual acceptance published a second revision.
  Both checks preserved existing and concurrent exposures.
- User recommendations returned the same ordered prefix for sizes 1, 3 and 8 as for 50.
  With rank-engine stopped, both targets returned eight results each with absent rank scores.
- LR and FM trained with inference stopped. The console activated both and successfully
  rolled back to LR. Restart restored LR. Against the same real engine and an isolated
  metadata store, lost-response and state-write faults reconciled to one activation each.
- Cluster smoke, all five distribution checks and 66 functional cases passed (29 API,
  12 Web Demo and 25 Chromium). The browser trained and deployed LR, FM and LightGBM,
  checked the rollback label and confirmation against the previous scene and version,
  compared the runtime path and restored the original model. The local `auto-test`
  revision was `2905a5c90c9dcf8f5d7c3d1f1100b23af8607b57`.
- ShellCheck 0.12.0 passed at the distribution workflow's error threshold.

## Monitoring observation

Both profiles rendered the embedded dashboard. The console HTTP proxy does not forward the
Grafana Live WebSocket upgrade. Chromium reported HTTP 400 for `/grafana/api/live/ws`.
A separate query through the cluster console returned `up=1` for all nine Prometheus
targets. Live streaming through this proxy remains unavailable.

## Release checks and scope

The candidate passed [Quality](https://github.com/open-rec/openrec/actions/runs/51934761714),
[Standalone E2E](https://github.com/open-rec/openrec/actions/runs/51934761706) and
[Cluster E2E](https://github.com/open-rec/openrec/actions/runs/51936461045).
The refreshed console passed its backend tests and a clean frontend build. Check
[release branch runs](https://github.com/open-rec/openrec/actions?query=branch%3Arelease%2F0.2.1)
against the commit for this tag.

This is a CPU source distribution. Local acceptance did not measure optional GPU or
live embedding deployments. Dependency scans found advisories for third-party Java and
PyTorch packages. A package match alone does not establish reachability. Use trusted
artifacts and review your resolved versions before deploying to a shared environment.
