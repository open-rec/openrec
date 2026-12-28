# OpenRec v0.2.3 candidate performance

See the [stability retest](burst/stability/README.md) for the updated
JSON handling and Cluster warmup settings. The matched version comparisons
below retain the original candidate and its failures.

**The largest change was fewer invalid responses under load.** Across four
matched candidate sweeps, all 224,000 timed requests returned 12 distinct
items. Every Cluster item had a finite rank score. The v0.2.2 controls had
3,389 invalid responses in 224,000 attempts. These counts exclude warmup.
The Cluster candidate had warmup failures and three measured New node timeouts.
A successful response alone cannot establish that every channel ran.

## Sizing the online path

Start around **16 to 24 concurrent clients** with 20 blocking API threads on
this host. At 24 clients, Standalone valid QPS rose from 303.27 to 312.98
and P99 fell from 116.88 to 114.93 ms. Cluster valid QPS rose from 245.61
to 258.98 and P99 fell from 166.35 to 161.81 ms. The 32- and 64-client
points added less than 5% throughput in both candidate modes and increased
P95 by at least 25% relative to 24 clients. At 256 clients the Cluster tail
regressed from 1,187.26 to 1,383.71 ms. Raising concurrency after throughput
flattens can increase queueing substantially.

Compare versions **within one mode**. Standalone records synthetic exposure.
Cluster also reads live New overrides when available, scores candidates on
a CPU rank worker and combines model and retrieval scores. It requires finite
rank scores to pass. These sweeps measure the API with streaming and training
absent from the measured stack. See the [mixed-load run](endurance/README.md)
for a separate Cluster with concurrent writes, feature refresh and training.

## What the success rate misses

The four version pairs below use 56,000 timed requests and 700 warmup requests
per sweep. Short lists count valid responses with fewer than 12 items.
Graph events count measured node failures, timeouts, cancellations and
deadline breaches. Several events can occur in one request.

| Mode | Threads | Version | Invalid | Short lists | Warmup invalid | Graph events |
|---|---:|---|---:|---:|---:|---:|
| Standalone | 20 | 0.2.2 | 130 | 0 | 3 | 659 |
| Standalone | 20 | 0.2.3 | 0 | 0 | 0 | 0 |
| Cluster | 20 | 0.2.2 | 168 | 0 | 2 | 838 |
| Cluster | 20 | 0.2.3 | 0 | 0 | 40 | 1 |
| Standalone | 32 | 0.2.2 | 1,243 | 0 | 20 | 6,183 |
| Standalone | 32 | 0.2.3 | 0 | 0 | 0 | 0 |
| Cluster | 32 | 0.2.2 | 1,848 | 0 | 76 | 9,130 |
| Cluster | 32 | 0.2.3 | 0 | 0 | 65 | 2 |

## 20 blocking threads

### Standalone · 0.2.2 → 0.2.3

Matched 7 levels at 8,000 requests each. Δ QPS requires both valid rates to reach 99.00%.

| Clients | Valid QPS | Δ QPS | Valid rate | P95 (ms) | P99 (ms) |
|---:|---:|---:|---:|---:|---:|
| 8 | 195.63 → 200.02 | +2.2% | 99.987% → 100.000% | 48.55 → 47.67 | 52.30 → 51.41 |
| 16 | 291.21 → 297.37 | +2.1% | 99.975% → 100.000% | 70.78 → 69.46 | 78.89 → 77.22 |
| 24 | 303.27 → 312.98 | +3.2% | 99.737% → 100.000% | 102.11 → 100.68 | 116.88 → 114.93 |
| 32 | 302.81 → 310.42 | +2.5% | 99.688% → 100.000% | 136.10 → 133.53 | 150.40 → 152.40 |
| 64 | 299.49 → 311.28 | +3.9% | 99.675% → 100.000% | 244.17 → 236.46 | 265.78 → 252.45 |
| 128 | 291.97 → 318.37 | +9.0% | 99.475% → 100.000% | 474.34 → 431.37 | 530.06 → 447.45 |
| 256 | 295.36 → 320.31 | +8.4% | 99.838% → 100.000% | 917.65 → 833.07 | 940.33 → 846.00 |

![Standalone comparison at 20 threads](standalone-20.svg)

[v0.2.2 measurements](standalone-20-v0.2.2.json) · [v0.2.3 measurements](standalone-20-v0.2.3.json)

### Cluster · 0.2.2 → 0.2.3

Matched 7 levels at 8,000 requests each. Δ QPS requires both valid rates to reach 99.00%.

| Clients | Valid QPS | Δ QPS | Valid rate | P95 (ms) | P99 (ms) |
|---:|---:|---:|---:|---:|---:|
| 8 | 157.08 → 164.00 | +4.4% | 100.000% → 100.000% | 65.15 → 62.01 | 71.33 → 70.21 |
| 16 | 232.11 → 243.21 | +4.8% | 99.862% → 100.000% | 94.95 → 90.13 | 114.63 → 115.32 |
| 24 | 245.61 → 258.98 | +5.4% | 99.562% → 100.000% | 132.60 → 123.53 | 166.35 → 161.81 |
| 32 | 246.62 → 257.41 | +4.4% | 99.800% → 100.000% | 176.96 → 168.56 | 238.73 → 223.62 |
| 64 | 251.22 → 252.77 | +0.6% | 99.763% → 100.000% | 303.98 → 325.94 | 383.62 → 383.49 |
| 128 | 247.90 → 249.46 | +0.6% | 99.638% → 100.000% | 597.18 → 611.30 | 638.78 → 651.89 |
| 256 | 243.45 → 247.17 | +1.5% | 99.275% → 100.000% | 1149.74 → 1240.75 | 1187.26 → 1383.71 |

![Cluster comparison at 20 threads](cluster-20.svg)

[v0.2.2 measurements](cluster-20-v0.2.2.json) · [v0.2.3 measurements](cluster-20-v0.2.3.json)

## 32 blocking threads

### Standalone · 0.2.2 → 0.2.3

Matched 7 levels at 8,000 requests each. Δ QPS requires both valid rates to reach 99.00%.

| Clients | Valid QPS | Δ QPS | Valid rate | P95 (ms) | P99 (ms) |
|---:|---:|---:|---:|---:|---:|
| 8 | 197.04 → 195.42 | -0.8% | 100.000% → 100.000% | 48.07 → 49.23 | 51.58 → 52.25 |
| 16 | 291.86 → 296.26 | +1.5% | 100.000% → 100.000% | 70.40 → 69.42 | 78.08 → 77.19 |
| 24 | 312.65 → 316.14 | +1.1% | 99.338% → 100.000% | 100.90 → 99.75 | 112.21 → 112.49 |
| 32 | 315.49 → 325.87 | — | 97.150% → 100.000% | 128.91 → 129.77 | 144.14 → 147.35 |
| 64 | 306.57 → 328.32 | — | 96.275% → 100.000% | 237.61 → 228.86 | 255.57 → 244.02 |
| 128 | 299.57 → 326.67 | — | 95.588% → 100.000% | 451.28 → 428.13 | 475.24 → 446.97 |
| 256 | 306.29 → 327.84 | — | 96.112% → 100.000% | 855.36 → 818.69 | 902.34 → 842.16 |

![Standalone comparison at 32 threads](standalone-32.svg)

[v0.2.2 measurements](standalone-32-v0.2.2.json) · [v0.2.3 measurements](standalone-32-v0.2.3.json)

### Cluster · 0.2.2 → 0.2.3

Matched 7 levels at 8,000 requests each. Δ QPS requires both valid rates to reach 99.00%.

| Clients | Valid QPS | Δ QPS | Valid rate | P95 (ms) | P99 (ms) |
|---:|---:|---:|---:|---:|---:|
| 8 | 161.88 → 163.62 | +1.1% | 100.000% → 100.000% | 62.63 → 61.99 | 68.24 → 67.97 |
| 16 | 239.28 → 243.66 | +1.8% | 99.938% → 100.000% | 90.61 → 88.55 | 104.60 → 102.75 |
| 24 | 250.01 → 258.45 | — | 98.375% → 100.000% | 137.81 → 130.09 | 179.60 → 157.18 |
| 32 | 254.55 → 265.33 | — | 95.463% → 100.000% | 175.14 → 173.92 | 219.93 → 227.64 |
| 64 | 244.62 → 266.55 | — | 93.825% → 100.000% | 323.77 → 308.50 | 392.40 → 359.93 |
| 128 | 247.86 → 266.79 | — | 94.188% → 100.000% | 588.78 → 567.22 | 637.42 → 619.92 |
| 256 | 261.38 → 271.81 | — | 95.112% → 100.000% | 1082.73 → 1090.85 | 1128.09 → 1174.65 |

![Cluster comparison at 32 threads](cluster-32.svg)

[v0.2.2 measurements](cluster-32-v0.2.2.json) · [v0.2.3 measurements](cluster-32-v0.2.3.json)

## Cluster follow-up

See the [Linux descriptor investigation](burst/descriptors/README.md)
for first traffic and fixed sweeps, and the
[New node investigation](burst/new-node/README.md) for per-search timings
and JVM lock contention.

The [burst investigation](burst/README.md) repeats the 128-client transition
with separate warmup counters, tests new connections immediately after
readiness and compares CPU placements. The following figures describe the
earlier candidate. They predate concurrent readiness checks and the request
admission ramp.


The first sweeps omitted the streaming job and its live New index. At 128
clients, the 20-thread and 32-thread candidates returned 40 and 65 HTTP 500s
respectively during level warmup. In the 32-thread logs the affected requests
included timeouts in filtering, trigger lookup, blacklist lookup and score
combination. In the timed samples New timed out once at 256 clients with 20
threads and once each at 32 and 128 clients with 32 threads. All three
responses still had a full ranked list.

Two more 20-thread runs used fresh volumes, identical CPU placement and the
same seven levels. Each returned 56,000 complete timed responses, with matching
graph counts and no measured node failures. All 700 level warmups returned valid
responses in each repeat.

| Initial state | Invalid during separate preconditioning / 2,200 | Peak valid QPS | P99 at 256 clients |
|---|---:|---:|---:|
| [Empty live index initialized by data-processor](cluster-20-initialized-repeat.json) | 0 | 259.12 | 1,223.46 ms |
| [Live index absent](cluster-20-absent-repeat.json) | 43 | 256.56 | 1,296.08 ms |

The second repeat had 40 empty responses and three HTTP 500s during the first
200 preconditioning requests. In the initialized repeat, inspecting all 100
warmup traces at 128 clients revealed timeouts in 14 requests, including
10 Hot and eight New events. Some overlapped. The absent-index repeat had
no such timeouts at that step. The evidence does not establish that a missing
index caused the burst or that creating it prevents one.

The saved sweeps predate separate warmup graph counters. The warmup trace
observations above came from service logs. The updated driver reports warmup
and timed counters independently. Recheck both when sizing a fresh deployment,
especially at abrupt increases in traffic.

## Reproduction and limits

- These are 2026-12-28 UTC runs on one shared Linux host with a Xeon Platinum
  8469C, 192 logical CPUs and two NUMA nodes. Serving containers shared logical
  CPUs 32–47 and the Python driver ran on 88–91. JVM options were
  `-Xms1g -Xmx3g -XX:MaxGCPauseMillis=40`. The two versions used the same
  host, infrastructure images and data files. Other tests used separate
  CPU sets on the same host. Shared resources and run order can affect small
  differences. These are single sweeps per setting and do not estimate
  confidence intervals.
- Each deployment started from clean volumes. The v0.2.2 sources came from
  local release tags with the released CPU model. The v0.2.3 sources came
  from the candidate working trees with a freshly built model, catalog 19
  and bootstrap build 21. The v0.2.3 refs in the JSON files are candidate
  manifest labels. They do not certify publication.
- Each deployment received a separate preconditioning pass at 8 clients
  with 200 warmup and 2,000 timed requests. These 2,200 requests are excluded
  from the tables. The [preconditioning records](preconditioning.json)
  preserve their results. Level warmups are also excluded from timed throughput.
- Use [the driver](../../README.md) against a fresh sample deployment for
  each thread setting, changing `SERVER_BLOCKING_THREADS` before startup.
  The driver replays an identical sequence of users for the two versions.
  Keep the same ordered steps for meaningful comparisons.

```bash
mode=standalone  # repeat with cluster in a separate deployment
./benchmark/run.sh "$mode" --fixed --concurrency 8 --warmup 200 --requests 2000
./benchmark/run.sh "$mode" --fixed --concurrency 8 16 24 32 64 128 256 --warmup 100 --requests 8000
```

The [earlier engineering studies](../v0.2.3-dev/README.md) used different
builds. Keep their original measurements separate.
