# Cluster strategies on public logs · v0.2.3-dev

**For a mix of relevance and catalog reach, try wide retrieval with LambdaRank.**
Across four KuaiRand windows this combination returned relevant items higher
in the list and covered more videos than either stock mode. Keeping the original
graph with the same model maximized mean NDCG but concentrated impressions on
a small catalog. Choose the smaller balanced pool when throughput matters more.

[All 70 runs and paired intervals](summary.json) · [Feature parity](parity.json) ·
[API load measurements](pressure.json) · [Reproduce](../../../README.md#cluster-strategy-replays)

## KuaiRand-1K

Each window has equal weight. Within a window each eligible user has equal
weight. The last two columns measure the share of eligible videos returned at
least once and the share of different-category pairs within a list. Top 10
includes the complete Web Demo For you DAG. Standalone bypasses model scoring.

| Graph and ranker | Recall@10 | HitRate@10 | NDCG@10 | Coverage | Diversity |
|---|---:|---:|---:|---:|---:|
| standalone | 0.645% | 7.144% | 0.008146 | 24.26% | 78.30% |
| default-lr | 1.883% | 16.948% | 0.025741 | 5.80% | 51.64% |
| default-lambdarank | 4.855% | 36.972% | 0.066278 | 4.25% | 63.12% |
| quality-lambdarank | 4.444% | 33.359% | 0.060488 | 0.82% | 70.94% |
| balanced-lambdarank | 3.650% | 30.752% | 0.055233 | 25.22% | 92.92% |
| reach-lambdarank | 3.480% | 29.982% | 0.051991 | 25.14% | 93.05% |
| wide-lr | 1.149% | 13.714% | 0.021290 | 32.01% | 93.43% |
| wide-binary | 3.620% | 29.460% | 0.051625 | 32.03% | 93.33% |
| wide-lambdarank | 3.754% | 31.202% | 0.057145 | 32.01% | 92.98% |

The three development dates favored wide LambdaRank on NDCG over wide Binary.
Wide LR alone lost recall against stock LR on average. The new model, channel
budgets and list rule work together. The April 21 check used an earlier,
separate target interval. It was held out of strategy selection. On that
date wide Binary narrowly led wide LambdaRank in both relevance metrics.
The data do not establish a universal winner between training objectives.

| Local cutoff | Users | Standalone Recall / NDCG | Default LR | Wide LambdaRank | Default / wide rank pool recall |
|---|---:|---:|---:|---:|---:|
| 2022-04-21 | 823 | 0.436% / 0.00546 | 2.280% / 0.02906 | 2.917% / 0.04262 | 68.27% / 79.19% |
| 2022-04-27 | 866 | 1.105% / 0.01021 | 1.608% / 0.01993 | 4.973% / 0.07699 | 68.30% / 80.92% |
| 2022-05-01 | 890 | 0.555% / 0.00882 | 1.007% / 0.02068 | 3.012% / 0.04431 | 65.80% / 77.98% |
| 2022-05-05 | 878 | 0.485% / 0.00810 | 2.639% / 0.03330 | 4.114% / 0.06466 | 60.38% / 73.46% |

Default LR and wide LambdaRank admit up to 1,000 and 1,350 candidates to
ranking respectively. The mean fraction of each user's targets within the
first 1,000 improved from 65.69% to 68.41%. Extending the pool raised it to
77.89%. Standalone's pool in the JSON covers all merged candidates.

### Uncertainty

Paired 95% intervals use 2,000 user bootstrap draws per window with seed 42.
Each cell is wide LambdaRank minus the indicated control. Recall uses percentage
points and NDCG uses absolute units. April 21 Recall against default LR is
inconclusive. Windows share users and training dates. These intervals describe
individual windows without a multiple-comparison correction.

| Cutoff | Recall vs Standalone | NDCG vs Standalone | Recall vs default LR | NDCG vs default LR |
|---|---:|---:|---:|---:|
| 2022-04-21 | [1.9139, 3.1222] | [0.0308, 0.0441] | [-0.1097, 1.3233] | [0.0074, 0.0198] |
| 2022-04-27 | [2.9341, 4.7971] | [0.0577, 0.0757] | [2.4294, 4.2683] | [0.0482, 0.0660] |
| 2022-05-01 | [1.8726, 3.1261] | [0.0294, 0.0418] | [1.3450, 2.7059] | [0.0179, 0.0297] |
| 2022-05-05 | [2.9581, 4.3900] | [0.0488, 0.0643] | [0.8977, 2.0212] | [0.0243, 0.0380] |

## EB-NeRD small · diagnostic only

The news bootstrap used an explicit minimum AUC of zero because the original
impression models missed the usual 0.70 gate. The replay covers 230 users
and six hours of targets. Coverage remains below Standalone, and widening
the pool adds little to news retrieval. Keep this dataset out of promotion
decisions until its bootstrap gate can be met.

| Graph and ranker | Recall@10 | HitRate@10 | NDCG@10 | Coverage | Diversity |
|---|---:|---:|---:|---:|---:|
| standalone | 2.116% | 3.913% | 0.009237 | 34.00% | 67.71% |
| default-lr | 15.370% | 25.652% | 0.075091 | 10.71% | 83.01% |
| balanced-lambdarank | 40.640% | 56.087% | 0.253781 | 30.35% | 91.47% |
| wide-binary | 36.882% | 52.174% | 0.239791 | 28.82% | 91.16% |
| wide-lambdarank | 40.713% | 55.652% | 0.253883 | 29.76% | 91.30% |

## Latency and throughput

The May 5 API workload uses the original service build without the private
candidate observer. Each service on the isolated network shares the same
18 logical CPUs. The client runs on separate CPUs. Each level starts with
100 warmup requests. A valid response contains ten distinct cards and the
expected rank score presence for that profile. Results include HTTP errors
in the latency distribution and exclude them from valid QPS. These fixed
concurrency tests do not establish peak capacity.

At 16 clients we sent six passes through 878 users per policy. A 20 ms
blacklist deadline caused three HTTP 500 responses for wide. A single
Standalone failure occurred in the shorter sweep, and its initial cold
warmup was also incomplete. The failures stopped the merge before any
unfiltered results could be returned. We repeated the longer sweep with a
50 ms blacklist deadline on every graph. All four completed 5,268 valid
responses. These are single-machine measurements with warm services.

| 16 clients, 50 ms blacklist budget | Valid QPS | P50 ms | P95 ms | P99 ms |
|---|---:|---:|---:|---:|
| Standalone | 263.96 | 60.28 | 70.43 | 76.86 |
| Cluster default LR | 250.84 | 62.62 | 78.98 | 90.15 |
| Cluster balanced LambdaRank | 393.41 | 40.33 | 57.18 | 65.36 |
| Cluster wide LambdaRank | 318.54 | 49.38 | 72.33 | 81.88 |

Short sweeps with the original 20 ms budget show considerable P99 variation.
Wide ranged from 77.6 to 165.5 ms at 16 clients across four completed short
rounds. The longer results support a throughput improvement. They leave tail
latency under sustained or bursty traffic open. The raw aggregates include the
two completed cold measurements, short passes in forward and reverse order,
the longer sweep and its deadline retest. Standalone already used 50 ms in
the first longer sweep. Guard changes only the blacklist node budget.

## Scope and controls

- These experiments use isolated rec-server profiles, Redis, Elasticsearch,
  rank-engine on CPU for Cluster, and the real Java SDK and Web Demo. The
  offline jobs and streaming writers were idle. Both profiles used a frozen
  clock, identical inputs and disabled exposure writes. Other tabs bypass this
  ranking path. No production defaults changed.
- The [public projection](../../../README.md) requires at least 40 historical
  impressions per video. Most future click pairs fall outside the projected
  catalog. Results apply to eligible logged clicks. They cannot estimate a
  live CTR lift or address exposure bias. Video category uses the first tag.
- All 51,618 scored Web Demo requests returned full lists with successful DAG
  traces, zero deadline misses and all expected rank scores. Warmup restarted
  after graph changes and was excluded. A private test build captured the
  ordered candidate IDs after graph execution. Only aggregates are published.
  Serial timings in summary.json include observer overhead.
- Each public split uses six inner label windows. Features stop before the
  user's first decision per window. Ranker validation uses the sixth window.
  Binary fits 120 trees. LambdaRank also uses NDCG@10 early stopping. The
  sampled-negative AUC differs in meaning from the historical bootstrap AUC.
  Redis and offline vectors matched for all entities in every split.
- Two independent April 27 retrainings reproduced both models and both
  sidecars byte for byte after canonicalizing JSON keys. The original run
  hashes reflect the earlier key order. Decoded feature definitions and
  model weights were identical. Production activation remains opt-in.
