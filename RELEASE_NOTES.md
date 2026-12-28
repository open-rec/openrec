# OpenRec v0.2.3

OpenRec v0.2.3 adds end-to-end recommendation evaluation, unifies the Hot and
New boards on Elasticsearch and makes it easier to measure serving stability
while Cluster refreshes features and trains models.

## Evaluate a recommendation policy

[Evaluation](https://github.com/open-rec/openrec/tree/v0.2.3/evaluation) measures the complete serving graph behind For you,
Popular and New arrivals. The public-data studies replay KuaiRand-1K and EB-NeRD
at historical decision times. Compare the same users, cutoff and tab across
policies. Inspect Recall, NDCG, coverage and diversity alongside ranking failures
and node timeouts. Results on the synthetic startup fixture are regression
checks.

[Ranking comparisons](https://github.com/open-rec/openrec/blob/v0.2.3/evaluation/results/v0.2.3-dev/strategies/README.md)
cover LR, FM and LightGBM. A higher validation AUC alone does not establish
a better final list. The [news study](https://github.com/open-rec/openrec/blob/v0.2.3/evaluation/results/v0.2.3-dev/news/README.md)
documents the effects of freshness, coverage and feature latency. These studies
used development builds. Keep the recorded revisions, eligibility criteria
and diagnostic model gates with each result.

## Serving and data processing

- Both modes read Hot and New from published Elasticsearch indexes. Standalone
  has no Kafka dependency and no live New feed. Refresh its snapshots to make
  new items eligible.
- In Cluster, scheduled Spark jobs publish versioned snapshots. Spark Streaming
  or Flink projects item changes into the live index. The reader merges eligible
  items, respects deletions and expiry, and suppresses duplicates. An offline
  alias rollback leaves the live index in place.
- Inspect a scene in the console's recall index page. Board previews call the
  protected serving reader without writing exposure history.
- Optional incremental refresh updates rank features from Redis between full
  rebuilds. Measure event-to-score delay alongside throughput and tail latency.
  The optional Python GC and thread settings used in endurance testing require
  separate validation on your own hardware.

## Cluster admission

The service now verifies the configured routes in parallel, blocks readiness on
rank failures and limits the number of new recommendation graphs when traffic
resumes. Inspect `admissionLimit` at `/ready`. Review the [startup settings](https://github.com/open-rec/openrec/blob/v0.2.3/docs/recommendation-readiness.md#cluster-startup-under-burst-traffic)
and [burst results](https://github.com/open-rec/openrec/blob/v0.2.3/benchmark/results/v0.2.3/burst/README.md) before rollout.
The container launcher now prepares the Linux file descriptor table before
starting Java. The server selects the bundled JSON-P provider at startup
and reuses Jackson buffers on the thread decoding a batch of Redis items.
Cluster now runs 768 initial graph probes in groups of eight. Account for
the longer startup and slower increase in concurrency after idle periods.
The [stability retest](https://github.com/open-rec/openrec/blob/v0.2.3/benchmark/results/v0.2.3/burst/stability/README.md)
covers these changes and includes the earlier cold-start failures.
The final nine local runs returned complete lists on all 205,500 requests,
including warmup, with zero node failures, timeouts or cancellations. These
runs isolated serving from concurrent writes. Cluster P99 reached 1.25 seconds
at 256 clients. Check tail latency through your own network path.

## Local measurements

At 24 clients with 20 blocking threads, valid throughput increased by 3.2%
in Standalone and 5.4% in Cluster compared with v0.2.2. The [capacity
report](https://github.com/open-rec/openrec/blob/v0.2.3/benchmark/results/v0.2.3/README.md) records the earlier Cluster warmup
failures, three measured New node timeouts and a higher P99 at the highest
tested concurrency. The [mixed-load test](https://github.com/open-rec/openrec/blob/v0.2.3/benchmark/results/v0.2.3/endurance/README.md)
passed 554,411 requests with live updates and six training jobs
using the documented opt-in settings.

## Try OpenRec v0.2.3

Use the [component list](https://github.com/open-rec/openrec/blob/v0.2.3/release/COMPONENTS.md) and a disposable workspace.
Run these commands on Linux with Docker Compose v2, JDK 21, Maven 3.9+,
Python 3, Bash, Git, curl and rsync.

```bash
git clone --branch v0.2.3 --depth 1 https://github.com/open-rec/openrec.git openrec-workspace/openrec
cd openrec-workspace/openrec
./scripts/release/checkout-components.sh
./standalone/start.sh
./autotest/run.sh standalone
```

Open the [demo](http://127.0.0.1:12345). Use `./cluster/start.sh` in a separate
environment for streaming, ranking and scheduled publication. Review the
[validation record](https://github.com/open-rec/openrec/blob/v0.2.3/release/VALIDATION.md) and [benchmark method](https://github.com/open-rec/openrec/tree/v0.2.3/benchmark).
Compare throughput within each mode. Cluster also performs online ranking and
requires finite rank scores on every result.

## Upgrade and rollback

- Save serving graphs, aliases, model releases, fitted feature spaces and
  streaming checkpoints before upgrading. Keep the previous stack available.
- Use the matching Java protocol and operation plug-in. Replace old JARs.
  Recommendation API v1 and the Kafka mutation envelope remain compatible.
- Deploy catalog 19 and the matching algorithm and rank-engine together. Four
  temporal feature definitions now support online scoring. Rebuild sample
  artifacts with build 21 or install the corresponding verified CPU bundle
  from this release. Keep custom checkpoints paired with their original
  feature spaces.
- Check Elasticsearch access from streaming workers. Verify daily publication
  and live inserts, updates and deletes before switching traffic. Test checkpoint
  recovery on an isolated copy.
- To roll back, restore the previous component set, aliases, graph and model
  artifacts together. Stop incompatible streaming writers before restoring
  their matching checkpoint and replay position. Preserve durable data.
