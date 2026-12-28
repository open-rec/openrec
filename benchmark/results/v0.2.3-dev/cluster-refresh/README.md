# Cluster recommendations during streaming writes and refresh · v0.2.3-dev

With the same live write load, **mean valid throughput rose from 134.71 to
147.19 requests/s (+9.3%)** during overlapping model changes and full scans.
Mean run-level **P99 fell from 204.3 to 154.8 ms (−24.2%)**. The two optimized
runs returned 8,843 complete ranked lists. Three rank deadlines had been
missed in the equivalent 8,094 attempts with the earlier scanner.

## Isolating the changes

| Live traffic, 8 clients | Attempts | Valid requests/s | P99 ms | Rank timeouts | Peak rank RSS MiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| Writes only, previous scan | 5,005 / 5,047 | 166.59 / 167.91 | 75 / 79 | 0 / 0 | 1,194 / 1,193 |
| Writes only, optimized scan | 4,909 / 5,093 | 163.58 / 169.57 | 85 / 78 | 0 / 0 | 992 / 1,146 |
| Two full refreshes, previous scan | 4,384 | 145.96 | 171 | 0 | 1,255 |
| Two full refreshes, optimized scan | 4,631 | 154.19 | 136 | 0 | 1,219 |
| Refresh plus LR → FM → LR, previous scan | 4,003 / 4,091 | 133.22 / 136.20 | 207 / 202 | 2 / 1 | 1,235 / 1,384 |
| Refresh plus LR → FM → LR, optimized scan | 4,408 / 4,435 | 146.73 / 147.65 | 150 / 159 | 0 / 0 | 1,171 / 1,372 |

Each cell with two values shows separate 30-second runs. All rows above used
zero producer linger, one new article and 32 clicks per second. Every one of
the 300 articles reached ES New and received a rank score. All 9,600 clicks
matched the expected counts on both item and user keys. In the optimized
mixed windows the P95 time to a first nonzero score was 4.49 and 4.34 seconds.
The same probe took 2.32 and 2.60 seconds with writes only. Full reconciliation
still delays visibility.

The user model now reads only user data for both sides. Both models batch Redis
reads with `MGET` and skip window matching when no histogram exists. A full
refresh without a model switch took 3.62 and 3.39 seconds, down from 5.43
and 5.36. With a switch in flight, mean refresh wall time fell from 8.24 to
5.58 seconds. Rank node P99 fell from 163 and 159 ms to 108 and 121 ms.
Steady throughput and peak RSS varied across runs. The short runs support
a refresh latency improvement, with insufficient evidence for a lasting
memory reduction.

The producer change was measured separately. The original 100 ms linger
applied to a producer that waits for an acknowledgement per record. Median
wall time to acknowledge an article and its 32 clicks fell from 3,354 ms
to 32 ms and 22 ms in the two steady trials with immediate sends. The same
writer completed 9 batches in the first window and 30 in each later one.
Acknowledgements still use `acks=all`. Kafka delivery precedes asynchronous
projection. This rate-limited single writer does not measure broker capacity.

## Automatic refresh stress

A separate 60-second test shortened the ordinary refresh interval to eight
seconds, kept live writes on and switched to FM and back. This stresses the
request-triggered background refresher well beyond the 300-second default.
The service was restarted between the two GC settings. Each pair includes a
follow-up on the same instance. The thresholds refer to the optional rank
process setting, where zero leaves Python's GC policy unchanged.

| Threshold | Successful background item refreshes | Complete / attempts | Valid requests/s | P99 ms | Peak rank RSS MiB |
| --- | ---: | ---: | ---: | ---: | ---: |
| Default | 4 | 8,934 / 8,954 | 148.82 | 191 | 1,268 |
| Default | 5 | 8,607 / 8,664 | 143.36 | 205 | 1,402 |
| 7,000 | 4 | 9,037 / 9,037 | 150.53 | 151 | 1,337 |
| 7,000 | 5 | 8,989 / 8,989 | 149.74 | 159 | 1,474 |

The two windows with `RANK_GC_THRESHOLD=7000` passed all checks across
18,026 requests. Peak rank RSS reached 1,474 MiB in the second window.
That setting needs a longer memory test before wider use.

**Both default GC windows failed validation.** The first recorded seven
missing ranks, seven empty responses and six HTTP 500 responses. The second
recorded 56 missing ranks and one HTTP 500. Graph traces show that complete
lists can also hide partial recall failures. At 12:56:59 UTC a 531 ms ES
young collection coincided with eight requests missing recall deadlines.
The second window's rank timeouts clustered around two event-loop delays of
1.32 s and 1.07 s. A separate 1.25 s delay occurred during warmup.

During later runs independent single-CPU processes sleeping for 10 ms
occasionally woke more than a second late, including on CPUs in the service
set. This is evidence of host scheduling noise. The data cannot isolate the
GC effect or show that a higher threshold eliminates these failures. Keep
the default unchanged and repeat on dedicated hardware before setting an SLO.
Warmup failures also occurred outside the reported windows, including a
rec-server operation timeout and a separate ES safepoint delay of 916 ms.

## Consistency checks

In a separate live probe on the same stack, five clicks changed a new article's
LR score from 0.10973724 to 0.07105129. A forced rebuild agreed within
1.5 × 10⁻⁸. A deliberately mismatched FM checkpoint and LR sidecar returned
business error 1003. The active LR scores and the ordered recommendation
probe were unchanged. After deletion the item disappeared from ES New,
returned a zero score, and stayed absent after another full rebuild.

The distribution's event parity and entity delete checks passed with endpoints
redirected to the isolated containers and tombstones read from Spark's local
partition files. They checked out-of-order mutations, online time buckets,
Redis cleanup and deletion history. The checks used the stock fixtures.
A separate 10,000-item FM HTTP smoke test produced 7,036 valid requests and
zero score differences in 395 probes after a rebuild.

## Test conditions

The [measurements](measurements.json) include fixture hashes, API outcomes, per-run
Prometheus deltas, model probes, observed event counts and sampled RSS. The rank
node timings were joined from the matching rec-server request IDs. Each run has
one trace per attempt. The rows describe this development checkout on one shared
host. They do not establish a production capacity limit or a release comparison.

- The services shared 24 logical CPUs (32–55) on an Intel Xeon Platinum 8469C.
  The driver used CPUs 92–95. The isolated network ran rec-server with the
  Cluster profile, Redis 7.2, Elasticsearch 8.5 with TLS, a single Kafka 3.7.1 broker
  with two partitions per topic, Spark 4.0.4 in `local[4]` and one CPU rank worker
  with PyTorch 2.10. The 300 ms RankNode budget and the stock item graph stayed
  unchanged.
- The initializer loaded 10,000 users, 10,000 items and 143,488 events.
  Bootstrap artifacts were rebuilt from the same fixture and feature catalog v19.
  LR and FM used eight epochs and the FM factor dimension was eight. The user
  model stayed on LR. The test exercised rank-engine activation directly.
- Eight closed-loop clients cycled through the benchmark's 3,401 readers on
  `scene_0`. Each request asked for 12 items. Here a full response also requires
  a positive rank score on every item, specific to these two sigmoid models.
  The ordinary benchmark accepts zero scores.
- A separate writer inserted one article and a batch of 32 clicks from distinct
  readers, waiting at least one second between starts. New reader IDs and a
  separate scene per run kept these writes out of the measured readers' histories.
  The driver checked ES New membership, nonzero rank score and all clicks in the
  Redis item snapshot independently every 200 ms, then checked every reader's
  total. Times start before the item POST. Visibility includes polling delay.
  A first score can precede the click update.
- The forced tests used `FEATURE_DELTA_SECONDS=1`, `FEATURE_REFRESH_SECONDS=300`
  and the optional `RANK_GC_THRESHOLD=7000`. Both targets refreshed on each
  `POST /model/refresh-features` at 3 s and 18 s. Mixed runs additionally called
  `POST /model/load` at 3.5 s and 18.5 s. Overlap describes requests in flight.
  A lock serializes actual publication, so the durations include queueing.
  The writer and clients stayed active until the operations completed.
- The comparison reused the streaming services and added isolated IDs over time.
  The rank process restarted for the optimized runs. RSS is sampled from Linux
  `VmRSS` every 200 ms. Process age, allocator reuse, warmup and shared CPU
  contention can affect the peaks. Only two mixed windows per configuration
  were measured. We weighted both windows equally when calculating means.
- Spark persisted partitioned history to the container filesystem. HDFS, HBase,
  Airflow, rec-console publication and background offline training were outside
  this run. This complements the [million-item rank-only study](../feature-refresh/README.md).

## Reproduction

Use a disposable sample Cluster with the defaults above and both model bundles
available. Start it with incremental updates enabled on the Spark driver and
rank-engine. Warm the default graph before measurement. Set `SERVING_GRAPH_TOKEN`
to the value of that environment. Install `redis>=5,<9` in the driver's Python
environment. The script inserts persistent data, activates FM and reloads the
bootstrap LR model. It can leave a different model active if interrupted.

```bash
./benchmark/run.sh cluster --fixed --concurrency 8 --warmup 200 --requests 2000
for phase in steady mixed refresh steady mixed; do
    python3 -m benchmark.cluster.refresh --disposable-cluster --case "$phase" \
        --server http://127.0.0.1:13579 --rank http://127.0.0.1:8123 \
        --redis-port 6379 --item-root /bootstrap-models/rank/item \
        --clients 8 --seconds 30 --clicks 32 --check
done
```

Adjust the ports and the in-container model root for private mappings. Repeat
`--pid NAME=PID` for each Linux service process to collect RSS. For the automatic
test, restart rank-engine with an eight-second full refresh interval.
Run two windows with `RANK_GC_THRESHOLD=0`, then restart with
`RANK_GC_THRESHOLD=7000` and repeat. Warm the graph after each restart.
Use `--case scheduled --seconds 60`. This case issues only the two model changes. The check requires
a successful background item refresh. `--check` prints JSON before exiting
nonzero on a validation error. The earlier configurations used the original
full scan code and, for the first pair only, a 100 ms producer linger.
