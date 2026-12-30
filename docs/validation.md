# Check the service, recommendation quality and throughput

[OpenRec](../README.md)

Choose a disposable deployment. Regression tests can change serving data, replay needs held-out events and the load generator can saturate the service.

See [application availability acceptance](reliability-acceptance.md) for the
Standalone restore, Cluster fault injection, daily publication and attribution checks.

## Autotest

Run the smoke suite against a running, isolated sample deployment. Pick the command that
matches the active mode. Python 3.10+ and the local Docker CLI are required.

```shell
./autotest/run.sh standalone   # for Standalone
# ./autotest/run.sh cluster    # for Cluster instead
```

Smoke checks service readiness, recall, ranking and user creation and deletion.
The [autotest guide](../autotest) explains how to run API, Web Demo and Chromium tests
and inspect the HTML, JSON and JUnit reports. Cluster `--suite full` also exercises the
five lifecycle checks in `deploy/cluster/verify/`, including daily publication and model rollback.
Use disposable data for full regression.

## Evaluation

[Hourly news replay](../evaluation/results/v0.2.3-dev/news/README.md) compares
the entire For you graph as 41 articles enter the Elasticsearch New index.
On one six-hour EB-NeRD diagnostic, Recall@10 was 26.43% for Standalone,
35.87% for Cluster Binary and 39.25% for Cluster LambdaRank. Binary reached
the most articles. The original bootstrap models missed the default AUC
gate. The report includes both runs, ingestion delays and a mixed load test.

[Cluster strategy comparison](../evaluation/results/v0.2.3-dev/strategies/README.md)
covers four KuaiRand-1K windows and a separate EB-NeRD diagnostic. The opt-in
wide graph with a multi-window LambdaRank model raised mean For you Recall@10
from 1.883% on stock Cluster to 3.754%, with 32.01% catalog coverage and
92.98% category diversity. The report includes the Standalone control,
paired user intervals and API throughput at fixed concurrency.

[KuaiRand-1K and EB-NeRD replay](../evaluation/results/v0.2.3-dev/public/README.md)
covers all three Web Demo tabs on held-out behavior logs. The v0.2.3-dev report
compares LR, FM and LightGBM inside the full Cluster DAG and measures how channel
scaling and category diversification change the final lists. The
[three-window backtest](../evaluation/results/v0.2.3-dev/rolling/README.md)
shows why the effect of event time encoding depends on the evaluation period.
The earlier
[v0.2.2 controls](../evaluation/results/v0.2.2/public/README.md) used live clocks.
Compare runs with the same clock, dataset, tab and deployment mode.

| Tab | What reaches the user | Additional checks |
|---|---|---|
| For you | Complete recommendation DAG in its final order | Full lists and cards carrying model scores |
| Popular | Active popularity table after exposure filtering | Training clicks per returned card |
| New arrivals | Active new-item table after exposure filtering | Age and share published within 24 hours of the cutoff |

To try the comparison without downloading datasets, use two recorded Cluster
runs on the [synthetic startup fixture](../evaluation/results/v0.2.2/tabs/README.md).

```bash
./evaluation/run.sh compare evaluation/results/v0.2.2/tabs/cluster-{1,2}.json
```

Follow the [evaluation guide](../evaluation) to compare a candidate release or DAG.
Use a disposable deployment. The regular demo has already loaded the held-out clicks.

## Benchmark

The [v0.2.3 candidate report](../benchmark/results/v0.2.3/README.md) compares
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
500s during warmup. The [stability retest](../benchmark/results/v0.2.3/burst/stability/README.md)
tracks the fixes and the cost of additional Cluster warmup. It measures the
first 100 simultaneous requests after restart separately from sustained traffic.
Across nine final runs with no concurrent writes, all 205,500 requests returned
complete lists with no graph failures, timeouts or cancellations. These runs
include 2,700 warmup requests.

The [hour-long Cluster test](../benchmark/results/v0.2.3/endurance/README.md)
returned complete ranked lists on all 554,411 timed requests with
live updates, model switches and six training runs. The slowest window's P99
was 92.52 ms at eight clients. This test used 32
blocking threads and opt-in worker settings on a shared host.

[Earlier development studies](../benchmark/results/v0.2.3-dev/README.md) ·
[v0.2.2 measurements](../benchmark/results/v0.2.2/README.md) ·
[v0.2.1 baseline](../benchmark/results/v0.2.1/README.md)

Start a fresh sample deployment, then run the matching command. The driver increases load
until it detects a plateau, overload or a configured limit. Standalone records exposures.

```shell
./benchmark/run.sh standalone   # for Standalone
# ./benchmark/run.sh cluster    # for Cluster instead
```

See the [benchmark guide](../benchmark) for workload details, stop conditions and how to
repeat a run around the throughput limit.
