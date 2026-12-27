# Evaluate OpenRec's three item recommendation tabs

Compare **the same dataset, tab and deployment mode** across versions.
See the [v0.2.2 public benchmarks](results/v0.2.2/public/README.md).
Score everything the user receives, in display order. A new recall method, model or allocation rule earns its place by improving
the complete strategy. Keep the three sets of metrics separate. Each tab serves
a different goal and the fixture has no tab-specific click attribution.

## What gets measured · openrec-tabs-v1

| Tab | Web Demo request | Serving behavior | Additional diagnostic |
|---|---|---|---|
| For you · 猜你喜欢 | `GET /api/tab/guess` | SDK request using click history, complete DAG and final operations | Fraction of returned cards with a model rank score |
| Popular · 热门推荐 | `GET /api/tab/hot` | Active hot table with previous exposures excluded | Mean number of training clicks per card |
| New arrivals · 新品推荐 | `GET /api/tab/new` | Active new table with previous exposures excluded | Mean age in hours and fraction published within 24 hours of the cutoff |

The runner requests all three by default, in the order above. Each request sends
`scene`, `userId`, `size` and `ab`, with no search query, explicit trigger or held-out
IDs. Requests run once per case, sorted by scene and user, with no retries. The
runner preserves the Web Demo's ordering and filtering. A successful fallback
list still counts. A rank score of zero counts as present. The usual Standalone
graph bypasses model scoring and Cluster calls rank-engine.

A valid list has up to K resolved, distinct cards with finite scores in the correct
scene and catalog. We check tab, experiment, user and response size. An empty list,
invalid response or request error scores zero and stays in the denominator.
The report also records how often the tab returned all K cards. Card-level
diagnostics count every valid appearance, including repeats across users.
Age uses the original catalog publication time at the cutoff. The serving graph
uses its own clock for live windows. Record snapshot age and keep serving conditions
comparable across runs.

## Replay public behavior logs

Use [the public results and diagnosis](results/v0.2.2/public/README.md) for
recommendation quality. Use the [synthetic fixture](results/v0.2.2/tabs/README.md)
for repeatable integration and regression checks. Normal demo startup is unchanged.

Prepare either source with Python 3.10+ in a virtual environment. The optional
readers use the same pandas and PyArrow dependency ranges as
[experiments](https://github.com/open-rec/experiments). Obtain the official
[KuaiRand-1K](https://kuairand.com/) or [EB-NeRD small](https://recsys.eb.dk/dataset/)
files under the applicable dataset terms. The example uses the local layout of
the sibling experiments checkout. The commands run entirely on local files.

```bash
python3 -m pip install -r evaluation/requirements.txt
raw=../experiments/data/raw
./evaluation/run.sh public kuairand --raw "$raw/KuaiRand-1K" --output evaluation/.runtime/kuairand
./evaluation/run.sh public ebnerd --raw "$raw/ebnerd_small" --output evaluation/.runtime/ebnerd
```

The output includes a private CSV projection, `holdout.json` with the number
of distinct positive user/item pairs before and after catalog restrictions, and
`split/` with training rows, cases and checksums. Initialize services from
**only** `split/train`. Use a fresh store and a new bootstrap bundle per dataset.
Keep raw inputs, CSVs, case lists, per-request output and models local.

| Source | Pre-cutoff selection | Target |
|---|---|---|
| KuaiRand-1K | Standard feed, tab 1, non-random rows. Retain videos with at least 40 training impressions and a known prior upload date. | Future `is_click=1` on May 5–8, 2022. This signal can include valid plays depending on the interface. |
| EB-NeRD small | News published in the seven days before the cutoff. Select up to 1,024 users with at least five eligible impressions in the preceding 48 hours, ordered by the hash of the user ID. | Clicked articles among displayed items for six hours from 2023-05-24 12:00 in the source clock. |

KuaiRand uses `data/log_standard_4_22_to_5_08_1k.csv` and
`data/video_features_basic_1k.csv`. The cutoff is 2022-05-05 00:00 UTC+8 and
training spans 13 days. We interpret upload dates as local midnight. Video age
has day-level resolution. Use EB-NeRD for finer freshness measurements. The
news reader uses `articles.parquet` and `train/behaviors.parquet` only. It treats
naive timestamps consistently as UTC and preserves the source time differences.

Both projections use a single OpenRec scene. Each displayed item contributes
an exposure and a positive contributes a click with the same trace ID. The
first observed training timestamp stands in for registration and login.
We use local aliases, neutral profile fields, constant item weight and an expiry
in 2100. Only publication time and the original category or first video tag
inform item metadata. Treat that category as stable from publication. No revised
article text, full-period statistics or user profile exports enter the models.
Users, training thresholds and sampling never use future positives. The split
then applies the same unseen-target and warmup exclusions as the fixture.

## Prepare the synthetic snapshot

Use Python 3.10+ from the distribution root. Preparing data needs no services.

```bash
./evaluation/run.sh prepare
```

The command creates `evaluation/.runtime/split` and refuses to overwrite it.
Reuse the split for all runs. For another dataset, supply a new `--split` directory,
a `--data` directory with [OpenRec CSVs](../data) and an explicit `--cutoff` in Unix
seconds. Pass the same `--split` to the scoring commands and update the shell variable
below. Keep raw data, cases and generated bundles private.

## Evaluate an isolated deployment

Use a disposable host with a fresh checkout of the seven components and **empty stores**.
Stop other traffic, disable jobs that could change the snapshot and keep the graph and
model fixed. The ordinary demo loads the full event file and would expose the test labels.
Use separate clean environments for the two modes. Run the following in a new shell.
For the synthetic dataset use `split="$PWD/evaluation/.runtime/split"` instead.
For public data keep the release AUC threshold in effect for qualification.
The EB-NeRD diagnostic in the report did not pass that threshold.

```bash
split="$PWD/evaluation/.runtime/kuairand/split"
export OPENREC_DATA_DIR="$split/train"
export OPENREC_MODEL_ROOT="$split/models"
export OPENREC_EVALUATION_SERVER=http://127.0.0.1:13579
export OPENREC_EVALUATION_WEB=http://127.0.0.1:12345
export DEMO_EXPOSURE_MODE=viewport
export REC_SERVER_JAVA_TOOL_OPTIONS="-XX:MaxGCPauseMillis=40 -Dcollector.fake-expose.enabled=false"

./standalone/start.sh
./evaluation/run.sh standalone --split "$split" --output evaluation/.runtime/standalone
```

For Cluster, use the same environment variables and prepared split on the other host.

```bash
./cluster/start.sh
./evaluation/run.sh cluster --split "$split" --output evaluation/.runtime/cluster
```

Startup builds the model bundle from training data. Both exposure settings matter.
Viewport mode prevents automatic reporting when Popular or New arrivals render.
The JVM property disables synthetic impressions from the DAG. The evaluator never
sends browser feedback. Keep other clients away from these stores.

Use `--server` or `OPENREC_EVALUATION_SERVER` for the rec-server origin and
`--web` or `OPENREC_EVALUATION_WEB` for the Web Demo. The latter defaults to
`http://127.0.0.1:12345`. The runner checks the model manifest against the training
CSVs, verifies readiness, checks the Web Demo's backend and requires viewport mode.
It stops if the Web Demo reports a write. Discard a snapshot if feedback was written.

To score a previous release, run this evaluator with `--distribution-root` pointing
at the deployed distribution checkout and `--model-root` at its matching bundle.
Keep the corresponding rec-algorithm checkout next to the distribution. The
manifest describes the selected local checkout. Verify the deployed profile,
data, graph, model and exposure settings separately. Public endpoints cannot
attest to all of them. Never point the evaluator at a production API.

## Compare versions or complete DAGs

Each run writes a new `summary.json` and `report.md`. The default K is 10 and the
client timeout is five seconds. Use `--board guess`, `--board hot` or `--board new`
to request one tab. Use the first complete baseline in the corresponding mode.

```bash
base=evaluation/results/v0.2.2/public
./evaluation/run.sh compare "$base/kuairand-standalone.json" evaluation/.runtime/standalone/summary.json
./evaluation/run.sh compare "$base/kuairand-cluster-repeat.json" evaluation/.runtime/cluster/summary.json
```

For a DAG experiment, first enable and warm the candidate route on the isolated
deployment. Ensure the Web Demo's `ab` parameter selects that experiment. Substitute
its name for `trial`. Keep the remaining serving conditions fixed.

```bash
./evaluation/run.sh cluster --split "$split" --board guess --experiment trial --output evaluation/.runtime/trial
./evaluation/run.sh compare --board guess evaluation/.runtime/cluster/summary.json \
  evaluation/.runtime/trial/summary.json
```

The comparison shows absolute changes per tab. It requires the same mode,
protocol, split including the case hash, K, timeout and tabs. Selecting one
tab for comparison requires its presence in both reports. Failures on the
selected tab block comparison. Preserve failed runs to assess reliability.
The scoring command exits with 0 on success, 1 for scored failures and 2 for
setup or input errors.

## Diagnose a difference between modes

Use the same distribution, graph inputs and **exact same model bundle** on both
deployments. For this diagnostic, run both profiles against isolated copies of
the same snapshot, or sequentially against a disposable read-only snapshot.
Use the exposure settings above. Keep the model bundle fixed even when the
Standalone profile bypasses scoring. Supply the correct Web Demo and rec-server
origins for each command.

```bash
work=evaluation/.runtime/kuairand
./evaluation/run.sh standalone --split "$work/split" --save-lists --output "$work/standalone"
./evaluation/run.sh cluster --split "$work/split" --save-lists --output "$work/cluster"
./evaluation/run.sh paired "$work/standalone" "$work/cluster" --split "$work/split" \
  --output "$work/paired.json"
```

The optional `--save-lists` writes a private `guess.jsonl` indexed by case
position. The paired command checks hashes and recomputes scores before comparing
final lists. The resampling unit is the user, keeping all of a user's scenes
and both strategies together. The 95% percentile intervals use 2,000 draws and
seed 42. Deltas equal right minus left. Wins count user/scene pairs. Seen cards
include any prior interaction, and the concentration count covers the ten most
frequently served items across the run. Exact matches require two valid lists
with identical order. Failed lists retain zero scores in the paired metrics.
Use these diagnostics to investigate causes. The separate release comparison
still requires complete results in the same mode.

To reproduce the ranking controls on an isolated Cluster, set `rank.open=false`
for the bypass profile. For the other controls leave ranking enabled. Starting
from the release item graph each time, change the rank node's `content.size`
between 1,000 and 3,000 and its `content.scoreStrategy.rankWeight` between
0 and 0.9. Keep `recallWeight=0.2`, warm each graph and score the final list.
For the exposure check restore the release graph and change only the filter
node's `content.filterMap.expose.duration` to
`86400 + deployment_epoch_seconds - split.cutoff`. See the
[measured conditions](results/v0.2.2/public/README.md) for clock limitations.
Use a separate output directory for each condition.

## Train and holdout split · item-click-v1

- The sample cutoff is **2026-08-19 00:00 UTC**. Events before the cutoff enter training.
  Later events, including ties at the cutoff, stay outside training.
- Keep users registered before the cutoff. Replace a later login timestamp with registration
  time. Keep active items published and last modified before the cutoff and unexpired at it.
  This conservative rule drops later edits because the CSV has no historical item snapshots.
  Treat remaining profile fields as static. Custom exports must supply point-in-time attributes.
- Each returning user/scene pair with an unseen click contributes one case per tab.
  Use distinct clicked items never seen in any prior event for that pair. Exclude the first
  training click's pair used by startup checks. This measures discovery for returning users.
  Cold start and repeat consumption need separate protocols.
- Keep cases with exposure history alone as well as those with prior clicks. Each report
  gives the count of pairs with at least one training click in that scene.
- Each pair has equal weight. Precision divides hits by K, including short lists. Recall
  divides by relevant items. Hit rate measures any hit. MRR uses the reciprocal rank of
  the first hit. NDCG uses binary gains with log-base-two discounts and an ideal list of
  up to K relevant items. Diversity is the fraction of unordered returned pairs with distinct
  categories, zero for fewer than two results. Coverage divides distinct returned items by
  the entire eligible catalog size. These logged clicks do not establish causal lift.

## Historical controls

The [earlier results](results/v0.2.2/README.md) remain reproducible. For a quick
offline check, run `./evaluation/run.sh popularity` after preparation. It ranks by
training clicks in each scene, breaks ties by ascending item ID and skips every
previously encountered item. A direct API control such as
`./evaluation/run.sh standalone --query item` sends a fixed search term and checks
the mode's rank contract. The comparator keeps both controls separate from tab runs.

Use [benchmark](../benchmark) for latency and throughput and
[experiments](https://github.com/open-rec/experiments) for dataset-specific
algorithm research. Run the offline tests with
`python3 -m unittest discover -s evaluation -t .`.
