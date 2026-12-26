# OpenRec v0.2.1 candidate validation

Local checks on 2026-12-26 used the [component commits](COMPONENTS.md), isolated build
directories, JDK 21 and offline Maven 3.9.9. The CPU rank-engine suite used the pinned
NumPy 2.3.5, pandas 2.3.3 and scikit-learn 1.7.2 versions. Spark ran locally.

| Scope | Command | Passed | Skipped |
|---|---|---:|---:|
| rec-server, four modules | `mvn clean install` | 173 | 3 |
| data-processor, shared core, Flink and Spark | `mvn clean verify` | 34 | 0 |
| sdk/java-client | `mvn clean install` | 7 | 0 |
| openrec/init | `mvn clean verify` | 14 | 1 |
| openrec/web | `mvn clean verify` | 2 | 0 |
| rec-algorithm | `python -m pytest -q test` | 190 | 0 |
| rank-engine | `python -m pytest -q test` | 132 | 10 |
| rec-console | `python -m pytest -q test` | 78 | 1 |
| sdk/python-client | `python3 -B -m unittest discover -s tests -q` | 7 | 0 |
| Distribution | `python3 -B -m unittest discover -s scripts/tests -q` | 56 | 0 |
| Auxiliary auto-test framework | `python -m pytest -q tests` | 22 | 0 |
| **Total excluding Go and nested subtests** | | **715** | **15** |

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
  and retry. DAG functions were exercised without a running Airflow scheduler.

## Outstanding before publication

The Docker daemon socket was inaccessible. Run hosted CI and isolated standalone and cluster
E2E on these exact commits, including real Redis, Kafka, Elasticsearch and Airflow. Run
`cluster/verify_daily_recall.sh` and `cluster/verify_rank_model.sh` against disposable data.
Confirm the scheduled probe preserves concurrent exposures, check console rollback in a
browser and verify GPU and live embedding paths where enabled. ShellCheck was unavailable.
Complete the [publication checklist](../docs/releasing.md), including remote checkout,
dependency and image review, before creating tags. No tag or remote release was created here.
