# Ranking during live catalog updates · v0.2.3-dev

**With one million items, the CPU FM ranker averaged 294 valid requests/s
during live updates, up from 103.** Mean run-level p99 fell from 352 to
42 ms. The old implementation rebuilt a dense projection index on every
delete. Each publication now shares the last full snapshot and replaces
only changed rows. The model and request payloads stayed the same.

[Measurements and score checksums](measurements.json) ·
[EB-NeRD full recommendation graph](../../../../evaluation/results/v0.2.3-dev/news/delta.md)

## HTTP scoring during writes

| Run in execution order | Valid requests | Valid QPS | p50 ms | p95 ms | p99 ms | Published batches | Polling time |
|---|---:|---:|---:|---:|---:|---:|---:|
| Before 1 | 2,054 | 102.3 | 34.0 | 273.7 | 357.2 | 24 | 15.22 s |
| After 1 | 5,780 | 288.8 | 27.1 | 37.2 | 43.6 | 75 | 1.04 s |
| After 2 | 5,976 | 298.6 | 26.2 | 36.0 | 40.9 | 75 | 0.97 s |
| Before 2 | 2,073 | 103.6 | 34.1 | 276.3 | 346.5 | 25 | 14.82 s |

The two paired runs yielded **2.85× throughput** and **88% lower mean
run-level p99**. A separate check of the packaged launcher reached
293.1 QPS and 41.3 ms p99. All measured responses were complete. No
incremental reader errors occurred. A preliminary attempt lost its idle
verification connection after load. The paired runs use a fresh connection
for verification and start with empty stores.

- A private Redis held all one million records. The real rank-engine
  process loaded them with its ordinary full scan. One Uvicorn worker
  used four logical CPUs, Redis used two and the external client used
  four. BLAS and OpenMP used one thread. The model was a seeded CPU FM
  with 16 factors and 33 input columns, including publication age.
- Eight clients made 120 warmup requests total, then issued closed-loop
  requests for 20 seconds. Each `POST /model/score/static` contained
  1,000 distinct candidates sampled from the stable ID range. An accepted
  response had 1,000 scores in the interval (0, 1]. Timing includes HTTP,
  response decoding and validation.
- Every 250 ms the writer sent 62 updates, one insert and one deletion.
  Each of 80 transactions wrote the entity keys and change stream directly.
  Polling waited 250 ms after each pass. Several transactions can coalesce
  into one publication. Total polling time includes idle checks and the
  final drain. The ordinary refresh interval was 300 seconds.
- After the final insert appeared, the client verified all 80 deletions,
  then forced a fresh scan and checked the same 401 scores again. Maximum
  absolute error was zero in every run. The response digests also matched
  across versions.

The baseline was the previous local v0.2.3 development implementation
with incremental Redis polling and whole-block copying. Both builds ran
on the same host in isolated Docker containers. The workload uses synthetic
records, a single reader, a fixed request clock and direct Redis writes.
It measures the ranking stage under catalog churn. It excludes Kafka,
streaming jobs, Elasticsearch retrieval and the rest of the recommendation
graph. These short runs do not establish a throughput ceiling or a change
in recommendation quality.

## Cost of a single publication

| Model | Catalog | IDs per batch | Update p50 ms before → after | Mixed p50 ms before → after | Mixed peak allocation MiB before → after |
|---|---:|---:|---:|---:|---:|
| FM | 10,000 | 64 | 12.46 → 4.84 | 14.20 → 4.80 | 2.91 → 0.21 |
| FM | 100,000 | 64 | 16.06 → 4.83 | 35.57 → 4.69 | 29.74 → 0.21 |
| FM | 1,000,000 | 64 | 68.81 → 4.85 | 450.42 → 4.71 | 275.82 → 0.21 |
| LR | 1,000,000 | 64 | 31.82 → 4.88 | 388.14 → 4.75 | 146.12 → 0.21 |
| LightGBM | 1,000,000 | 64 | 42.10 → 4.63 | 42.67 → 4.52 | 58.77 → 0.21 |
| FM | 1,000,000 | 1,024 | 95.86 → 24.48 | 473.41 → 22.88 | 276.31 → 1.93 |

The in-process test initializes an encoded catalog directly. Redis serves
the changed records and stream over a Unix socket. Each case uses four
warmups and 20 measured rounds per phase, updates first, then mixed
changes. The mixed batch substitutes one insert and one delete for two
updates. Refresh time covers the stream read, fetching and encoding changed
rows, projection and publication. The previous snapshot stays referenced
during publication to represent an in-flight request.

Peak allocation uses Python `tracemalloc` during the first warmup of each
phase, excluding the resident catalog. No tracing runs during timed rounds.
Each round also scores the same 1,000 requested IDs eight times. The
mixed request includes the deleted ID. The 12 before/after comparisons
produced identical float32 score digests. The JSON contains the scoring
latencies separately. For 1,024 mixed changes the FM scoring median rose
from 1.03 to 1.36 ms. The extra lookups matter when updates touch many
distinct rows.

## Memory and sustained updates

Incremental publication keeps one full base and a set of edits. Inserting
and deleting a new ID removes its edit. A deleted base ID needs a tombstone
until the next full scan. Sparse patches start with a flat map. When the
current patch size plus the incoming batch exceeds 8,192 IDs, the map
splits into 4,096 buckets. Subsequent publications copy only affected
buckets. Updated vectors own their storage so a single row cannot keep
an entire expired batch alive.

The sustained run used one million FM rows and 1,024 IDs per batch.
Across 300 measured update rounds, process RSS rose from 1,357.5 to
1,558.1 MiB. The next 300 rounds replayed the same random sequence with
one insert and deletion per batch. RSS reached 1,560.8 MiB and stayed
there over the last four samples. Median mixed refresh time was 27.39 ms
overall and 27.83 ms over the final 20 rounds. The JSON samples RSS
before each phase and every 50 measured rounds.

Allow memory for the base, distinct edits, live requests and full rebuilds.
Steady RSS on repeated IDs gives no bound for a stream of entirely new
IDs. Keep ordinary reconciliation enabled and measure the cost of periodic
full scans on the intended catalog. The smaller per-publication allocation
does not imply a similar reduction in total process memory.

## Reproduce

Run from the distribution checkout with sibling rank-engine and
rec-algorithm sources. Use a CPU-compatible ranking image containing
the service dependencies and Redis 7.2. The launcher mounts the source
trees read-only and publishes no ports. Set `RANK_CPUS`, `REDIS_CPUS`
and `CLIENT_CPUS` to disjoint CPU lists where available. Use the same CPU
placement for comparisons. The reported runs used `openrec/rank-engine:test`
and `redis:7.2-alpine`.

```bash
export RANK_IMAGE=openrec/rank-engine:test
./benchmark/run_feature_refresh.sh http 1000000
for size in 10000 100000 1000000; do
  ./benchmark/run_feature_refresh.sh patch --size "$size" --model fm
done
for model in lr lightgbm; do
  ./benchmark/run_feature_refresh.sh patch --model "$model"
done
./benchmark/run_feature_refresh.sh patch --batch 1024
./benchmark/run_feature_refresh.sh patch --batch 1024 --rounds 300
```

Each command emits JSON for the mounted implementation. To repeat a comparison
keep the harness fixed and run it against each pair of source trees.
