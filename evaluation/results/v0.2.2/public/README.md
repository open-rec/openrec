# OpenRec v0.2.2 on public behavior logs

On the selected KuaiRand-1K videos, Cluster recovered more positive targets than
Standalone. It also recommended a much narrower set of videos. The earlier
synthetic result was sensitive to rebuilding the model. The news experiment had
only 230 eligible users and failed the default model validation threshold.

## Three final lists at K = 10

The v0.2.3-dev driver scored the three Web Demo tabs on 2026-12-27. These are the
first runs, including failures. Popular and New arrivals gave identical aggregate
results across both profiles for each dataset. Each row refers to a single run.

| Source | Tab and mode | Hits | Recall | Hit rate | NDCG | MRR | Coverage | Diversity | Errors |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| KuaiRand | For you · Standalone | 64/12319 | 0.004854 | 0.068337 | 0.008095 | 0.023836 | 0.216906 | 0.835788 | 0 |
| KuaiRand | For you · Cluster | 205/12319 | 0.023992 | 0.201595 | 0.027762 | 0.063405 | 0.058781 | 0.607871 | 2 |
| KuaiRand | Popular · both | 51/12319 | 0.002929 | 0.054670 | 0.007022 | 0.022316 | 0.009959 | 0.912478 | 0 |
| KuaiRand | New arrivals · both | 322/12319 | 0.028540 | 0.287016 | 0.040203 | 0.095977 | 0.005344 | 0.881701 | 0 |
| EB-NeRD | For you · Standalone | 7/425 | 0.012464 | 0.030435 | 0.006209 | 0.006353 | 0.316471 | 0.680676 | 0 |
| EB-NeRD | For you · Cluster | 11/425 | 0.026232 | 0.047826 | 0.010139 | 0.006927 | 0.143529 | 0.845507 | 0 |
| EB-NeRD | Popular · both | 14/425 | 0.033333 | 0.056522 | 0.014310 | 0.012034 | 0.063529 | 0.793043 | 0 |
| EB-NeRD | New arrivals · both | 236/425 | 0.598188 | 0.743478 | 0.268231 | 0.175581 | 0.040000 | 0.883188 | 0 |

- **For you** uses the final order of the complete DAG. On KuaiRand the two
  modes recovered 21 common positives. Standalone found 43 additional positives
  and Cluster found 184. Cluster improved recall for 143 users and reduced
  it for 25. The remaining 710 tied. Ten videos accounted for 46.61% of Cluster
  cards, up from 30.54% in Standalone. Track coverage and concentration alongside
  relevance when tuning this strategy.
- **Popular** reads the deployed hot table after exposure filtering. Returned
  videos averaged 166.66 positive training events each. Articles averaged 96.41.
  Recent attention can move quickly, especially on news. The table is static
  during each trial.
- **New arrivals** averaged 0.87 hours of age on EB-NeRD. Every displayed article
  was published in the prior day. The news catalog excludes all articles published
  after the cutoff. This strongly favors recently published eligible articles.
  The video source gives dates only. All returned videos had a nominal age of
  24 hours, with identifier tie-breaking within a date.

The source logs do not identify an OpenRec tab. These metrics measure recovery
of future logged behavior under a shared eligibility rule. They cannot estimate
the actual CTR of a tab or establish a causal benefit. Use the same source, tab,
mode and eligibility rule for future comparisons. Do not average these rows.

## Why did Standalone appear stronger on the fixture?

The [original synthetic run](../tabs/README.md) matched 31 of 908 targets in
each mode. Recall was 3.4424% versus 3.3860%. Equal user/scene weights allow
different recall for identical hit counts. Just 167 of the 886 cases had a
prior click in the same scene. The other 719 cases carried most of the weight.

Rebuilding the bundle from the same training CSVs reproduced the 31 Standalone
hits. The new Cluster bundle recovered 33, with 13 targets in common. This
reversed the recall ordering. In the 167 cases with click history both modes
matched five targets. The remaining cases accounted for the two-hit difference.
The original run retained aggregates only, so the paired analysis applies to
the rebuild. It cannot pinpoint which cards changed in the original run.

| Source | Cluster minus Standalone Recall@10, percentage points | Paired 95% interval | NDCG@10 difference | Paired 95% interval |
|---|---:|---:|---:|---:|
| Fixture | +0.169 | [-1.025, +1.527] | -0.00007 | [-0.00592, +0.00610] |
| KuaiRand | +1.914 | [+1.400, +2.479] | +0.01967 | [+0.01518, +0.02444] |
| EB-NeRD | +1.377 | [-0.616, +3.587] | +0.00393 | [-0.00383, +0.01198] |

Intervals use 2,000 bootstrap resamples of users, keeping each user's scenes
together. They condition on the fitted bundle and observed cohort. Training
variation and production traffic differences are outside these intervals.

### Controlled changes to the complete DAG

We held the training snapshot, CPU LR bundle, user order, K, Web Demo and
operations plugin fixed. Each cell shows **positive targets recovered**.
The Cluster variants ran on the isolated serving process and were never
published to the shared deployment.

| Serving path | Ranking limit | LR weight | Fixture | KuaiRand | EB-NeRD |
|---|---:|---:|---:|---:|---:|
| Standalone | bypass | — | 31 | 64 | 7 |
| Cluster, ranking off | bypass | — | 31 | 64 | 7 |
| Cluster, weighted recall | 3,000 | 0 | 31 | 160 | 7 |
| Cluster, weighted recall | 1,000 | 0 | 28 | 178 | 7 |
| Cluster, wider ranking | 3,000 | 0.9 | 31 | 172 | 11 |
| Cluster, default | 1,000 | 0.9 | 33 | 205 | 11 |

With ranking disabled, Cluster produced the exact Standalone card order in
all 883 jointly valid fixture cases, 878 video cases and 230 news cases.
This localizes the systematic list differences to ranking and its input limit.
The [rank node](https://github.com/open-rec/rec-server/blob/v0.2.2/server/src/main/java/com/openrec/graph/node/item/RankNode.java)
also changes how recall scores combine. The default
[item graph](https://github.com/open-rec/rec-server/blob/v0.2.2/server/src/main/resources/item_graph.json)
takes up to 1,000 of 3,000 merged candidates. It combines a weighted sum of
recall channel scores at weight 0.2 with the LR score at weight 0.9 before
the channel allocation rule selects the displayed cards.

On KuaiRand, retaining all 3,000 possible candidates and applying the weighted
recall scores with zero model weight yielded 160 hits. Limiting this variant to
1,000 yielded 178. Restoring the model weight raised this to 205. The paired
recall gain from that last change was 0.275 percentage points with a 95% interval
of 0.100 to 0.485. With the model enabled, widening the limit reduced hits to
172 but increased category diversity from 60.79% to 73.04%. These effects
depend on this cohort, the candidate order and the particular fitted model.
The 850-article news catalog never reached the smaller limit.

### Historical timestamps

The default graph looks back 24 hours from the live server clock. The historical
exposures were outside that window. As a sensitivity check we reset the ranking
configuration, then set only the exposure filter duration to 86,400 seconds plus
the difference between publication of the test graph and the dataset cutoff.
This approximates a 24-hour filter at the prediction instant. The lower bound
moves by the duration of the run. Other time-dependent features still use
the service clock. Popular and New arrivals already filter the full exposure
history and do not use this graph.

| Source and mode | Default hits | Window-adjusted hits | Default cards seen in training | Window-adjusted cards seen in training |
|---|---:|---:|---:|---:|
| Fixture · Standalone | 31 | 31 | 3 | 3 |
| Fixture · Cluster | 33 | 33 | 4 | 4 |
| KuaiRand · Standalone | 64 | 64 | 2593 | 2540 |
| KuaiRand · Cluster | 205 | 206 | 1532 | 1415 |
| EB-NeRD · Standalone | 7 | 9 | 504 | 316 |
| EB-NeRD · Cluster | 11 | 16 | 652 | 318 |

## Data, failures and reproducibility

- [KuaiRand-1K](https://kuairand.com/) uses the standard feed (tab 1), excluding
  randomized impressions. The label is `is_click`, which can include valid plays.
  Only videos with 40 or more training impressions and prior upload dates
  qualify. Among the 990 training users, 12,396 of 457,169 future positive
  user/video pairs survived this catalog filter (2.71%). Removing prior
  interactions and the warmup pair left 12,319 positives for 878 users and
  a catalog of 4,117 videos. This subset emphasizes popular videos.
- [EB-NeRD small](https://recsys.eb.dk/dataset/) uses 1,024 users selected by
  training history. Of 1,228 future positive user/article pairs, 452 survived
  the 850-article snapshot restriction. The final 425 targets span 230 users.
  The initial LR validation AUC of 0.5941 failed the 0.70 release threshold.
  For **diagnostics only**, a separate disposable build with
  `OPENREC_DEFAULT_MIN_AUC=0` obtained 0.5883. The default threshold remains
  unchanged. KuaiRand passed that gate with LR, FM and LightGBM validation
  AUCs of 0.7136, 0.7103 and 0.7169 respectively.
- Each dataset used fresh Redis and Elasticsearch stores with matching
  v0.2.2 components and a CPU bootstrap bundle built only on training files.
  Both profiles shared that snapshot. We ran the serving paths without
  background feedback or training jobs. The evaluation users' Redis exposure
  histories matched before and after replay. We used a single sequential client,
  five-second request timeouts, default graph deadlines and no per-case retries.
- Every failed request scores zero. The first KuaiRand Cluster run had two
  combine timeouts and ten delivered cards without model scores. The zero-weight
  control had one failure. The rebuilt fixture had one Cluster failure, two in
  the repeat and three in the bypass run. The aggregate files record all other
  outcomes and the count of cards with model scores.
- The [KuaiRand Cluster repeat](kuairand-cluster-repeat.json) restored the original
  graph after the controls. It recovered 205 targets at Recall@10 of
  2.3992% with 0 failed requests. The window-adjusted KuaiRand
  Standalone run had one failure. We retained every attempt.

[Reproduction guide](../../../README.md) · [Video Standalone](kuairand-standalone.json) · [Video Cluster](kuairand-cluster.json) · [News Standalone](ebnerd-standalone.json) · [News Cluster](ebnerd-cluster.json)

The [fixture](fixture-diagnosis.json), [video](kuairand-diagnosis.json) and
[news](ebnerd-diagnosis.json) diagnostics include release pins, projection and
model hashes, sample counts, per-condition results and paired intervals.
The default pairing puts Standalone on the left. The model-weight pairing puts
the zero-weight Cluster run on the left. Private lists and source data stay local.
