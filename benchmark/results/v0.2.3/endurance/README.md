# Cluster under concurrent writes and training

All **554,411** timed requests returned 12 items with finite rank
scores. The item graph ran 554,411 times
without a failed, cancelled or timed-out node. The slowest five-minute P99
was **92.52 ms**. The average rate was
153.99 full lists/s with eight clients.

[Window summary](summary.json) · [History joins](history.json) · [Training checksums](training.json)

## Run conditions

- The scheduled test ran from 00:56:01 to 01:57:21 UTC on
  2026-12-28. The 12 windows cover 3,600.419 measured seconds.
  Between windows the writer stopped while a final observer drained pending
  updates and checked counters. The next window used a new scene and fresh readers.
- Serving ran on logical CPUs 0–23 with 32 blocking API threads. The data
  plane used CPUs 24–31 and 96–119. The client ran on 92–95. A separate
  volume and network isolated this run from the [throughput tests](../README.md).
  Both shared the physical host.
- The CPU rank worker used `FEATURE_DELTA_SECONDS=1`, `FEATURE_REFRESH_SECONDS=30`,
  `RANK_GC_FREEZE_STARTUP=true`, `RANK_GC_THRESHOLD=7000` and
  `RANK_THREAD_SWITCH_MS=1`. These are opt-in settings. The results do not
  establish an effect for any single change. Sampled worker RSS started at
  1,019.7 MiB, reached 1,524.5 MiB and ended at 1,341.3 MiB.
- Each second, the writer pushed one new item and 32 click events via
  rec-server. Kafka and Spark projected data into Elasticsearch, Redis,
  HBase and HDFS. The observer timed New board membership, a positive
  inference score and the complete item click count independently from
  the start of each write. Polling and stream batches contribute to the delay.
- The rank worker completed 72 model
  loads alternating between the bootstrap FM and LR checkpoints, with score
  checks after each load. Window counters recorded 72
  successful full item refreshes and 1,935
  published item delta batches.

## Window measurements

Each row links to its raw result. Visibility columns are window P95 in seconds.
P99 covers every recommendation attempt in that window.

| Window | Full lists | Valid QPS | P99 ms | New | Score | All clicks | Concurrent fit |
|---|---:|---:|---:|---:|---:|---:|---|
| [01](w01.json) | 46,012 | 153.36 | 86.24 | 9.775 | 10.154 | 8.617 | — |
| [02](w02.json) | 45,295 | 150.96 | 90.42 | 10.450 | 10.681 | 9.194 | LR |
| [03](w03.json) | 45,174 | 150.56 | 86.86 | 10.192 | 10.425 | 9.142 | — |
| [04](w04.json) | 46,485 | 154.93 | 87.74 | 7.439 | 8.017 | 7.066 | FM |
| [05](w05.json) | 46,690 | 155.61 | 85.03 | 9.815 | 10.136 | 9.116 | — |
| [06](w06.json) | 45,916 | 153.04 | 89.17 | 10.221 | 10.608 | 9.201 | LR |
| [07](w07.json) | 46,735 | 155.77 | 88.43 | 11.078 | 11.272 | 9.697 | — |
| [08](w08.json) | 45,952 | 153.15 | 90.40 | 10.622 | 11.384 | 9.721 | FM |
| [09](w09.json) | 46,748 | 155.80 | 88.17 | 9.805 | 10.617 | 8.669 | — |
| [10](w10.json) | 45,245 | 150.80 | 92.52 | 10.506 | 11.328 | 9.314 | LR |
| [11](w11.json) | 45,552 | 151.82 | 90.24 | 9.714 | 10.490 | 8.765 | — |
| [12](w12.json) | 48,607 | 162.00 | 86.71 | 10.256 | 11.681 | 9.325 | FM |

## Integrity checks and interpretation

All 3,600 item writes and 115,200 clicks reached the online checks. The Spark
audit joined events against the full history across UTC partitions. It verified
distinct event IDs, user-item pairs, login flags, item scenes and matching
user and item records for every window. Including the separate training scene,
HBase and HDFS contained 400 users, 3,616 items and 115,456 events each.

Airflow trained three LR and three FM models using the same isolated 16-user,
16-item, 256-event fixture with seed 42. Each family reproduced its model
and feature file hashes across all three runs. A diagnostic AUC floor of
zero allowed artifact validation. These outputs were never activated.
The [evaluation studies](../../../../evaluation/README.md) cover ranking quality.

Run the [endurance procedure](../../v0.2.3-dev/cluster-endurance/README.md)
with the settings above. Verify the saved windows from the distribution root.

```bash
python3 -m benchmark.cluster.endurance benchmark/results/v0.2.3/endurance/w??.json
```

The earlier studies reported missing ranks in both hour-long runs. This
candidate passed one hour with the specified configuration. The workload
does not cover a full daily index rebuild, broker loss or multi-day operation.
