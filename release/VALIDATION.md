# OpenRec v0.2.5 validation

## Scope

This release verifies the recommendation and feedback path on the sample
fixture. [Historical studies](../docs/validation.md) retain their original
dataset, hardware and version. A functional A/A exercise cannot establish
a statistically significant lift or validate long-running production traffic.

## Local regression

- Java 21 service, SDK, stream processor, initializer and Web Demo builds
  and tests. The SDK checks also cover the Go and Python clients.
- 126 console backend tests with Elasticsearch, 18 frontend tests and a
  production build. Rank-engine ran 188 tests on an NVIDIA H20.
- 218 algorithm tests including Spark. The evaluation and benchmark suites
  ran 46 and 47 tests respectively. The popularity baseline used 886 cases.
- 105 distribution checks, 27 autotest runner tests and 35 experiments tests.
  The feature catalog, Airflow workflow catalog and feature parity checks across
  Python, Spark and Flink passed. The default Java runs skip four integration cases. Separate opt-in runs
  verified Redis writes, Elasticsearch partial bulk failures, language vector
  alias replacement and query recall with Qwen3-Embedding-0.6B on a local H20.
- Rebuilt the sample models from raw inputs on CPU, packed 39 artifacts and
  installed them in an empty directory. Standalone then started with that bundle.

## Live checks

The local runs used separate Docker networks, volumes and port namespaces
to preserve an existing installation. The launchers reused local images with
the current service sources. Chromium drove the Web Demo and console.

- Standalone passed 15 API, 12 demo and 19 browser checks. The runner skips
  Cluster-only capabilities in this mode.
- Cluster passed 31 API, 12 demo, 29 browser checks and one model lifecycle
  test. The model test trained and deployed LR, FM and LightGBM, checked
  online scores, rolled back and restored the original model. A separate
  run delayed the feature catalog by 1.5 seconds and verified the selected
  user and item features in each trained model.
- Cluster exercised Kafka, the Spark streaming processor, entity deletion,
  online feature refresh, Hive analytics and the daily Airflow recall DAG.
  It verified Elasticsearch alias switches and live recommendations, trained
  LR and FM while inference was stopped, then published, rolled back and
  restarted inference. Flink was covered by tests and a platform smoke check.
- Grafana loaded 20 panels and Prometheus accepted all 25 queries in each
  mode. Standalone excludes the absent Kafka and HBase exporters. Cluster
  retains the exporters and both ranking model targets.
- The feedback regression waits for a visible card to reach the serving store
  before testing reset. In Cluster the browser and streaming processor report
  exposures asynchronously.
- In each mode, two users were assigned to opposite A/A groups. Each had
  one attributed exposure. One user sent the same click twice. Only that
  group recorded a single conversion. Opposite-group manual previews did
  not affect the totals. Both reports blocked promotion as expected.
- A live Spark report overlapped an Airflow training request. The runner
  rejected three submissions before execution and then accepted the same
  revision. The report and the training job both completed. Tests cover
  bounded retries and immediate failure on ambiguous responses.

## Reproduce

Use a disposable host with the [pinned sources](COMPONENTS.md). Follow the
[autotest guide](../autotest) for dependencies and test users. Run each mode
separately and stop it before switching.

```bash
./autotest/run.sh standalone --suite full --start
./standalone/stop.sh --with-storage
./autotest/run.sh cluster --suite full --start
```

## Release checks

Check the exact revision in [GitHub Actions](https://github.com/open-rec/openrec/actions)
for Quality, Standalone E2E and Cluster E2E. Before publishing, the release
workflow checks public component ancestry, both organization profiles and
the experiment compatibility lock, then verifies the source and CPU model bundles.
