# Evaluate OpenRec's three item recommendation tabs

Compare **the same dataset, tab and deployment mode** across versions.
See the [Cluster strategy comparison](results/v0.2.3-dev/strategies/README.md),
[v0.2.3-dev fixed-time replay](results/v0.2.3-dev/public/README.md),
[rolling event-time backtests](results/v0.2.3-dev/rolling/README.md) and
[v0.2.2 public benchmarks](results/v0.2.2/public/README.md).
Score everything the user receives, in display order. A new recall method, model or allocation rule earns its place by improving
the complete strategy. Keep the three sets of metrics separate. Each tab serves
a different goal and the fixture has no tab-specific click attribution.

## Module layout

`./evaluation/run.sh --help` lists the main evaluation commands. Run the helper modules
from the distribution root. The hourly replay and strategy comparison keep their original
`python3 -m evaluation.news` and `python3 -m evaluation.strategies` entry points.

| Directory | Responsibility | Entry points |
| --- | --- | --- |
| [data](data) | Synthetic and public dataset splits, event history | `./evaluation/run.sh prepare` and `public` |
| [serving](serving) | Item API client, tab replay, runtime verification, pressure and trace diagnostics | `./evaluation/run.sh standalone` or `cluster`, `python3 -m evaluation.serving.pressure` |
| [analysis](analysis) | Ranking metrics, paired analysis and rolling windows | `./evaluation/run.sh paired` and `rolling` |
| [strategies](strategies) | Serving graph policies and strategy comparison | `python3 -m evaluation.strategies.policies`, `python3 -m evaluation.strategies` |
| [news](news) | Hourly news replay, visibility checks, Spark workload and reporting | `python3 -m evaluation.news`, `evaluation.news.visibility` and `evaluation.news.report` |
| [tests](tests) | Protocol and result regression tests | `python3 -m unittest discover -s evaluation/tests -t .` |
| [results](results) | Versioned reports and measured summaries | Keep raw events and private replay files out of Git |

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
Age uses original publication time at the cutoff. Historical replay in v0.2.3-dev uses
the same cutoff for exposure and dislike windows, expiration checks when enabled, new
item retrieval, request timestamps and ranking features. The collector suppresses
simulated exposures. Service timeouts still measure elapsed time. Popular and New
arrivals use the Web Demo’s existing all-history exposure filter. The default For you
DAG uses a 24-hour exposure window.

## Replay public behavior logs

Use [the fixed-time results](results/v0.2.3-dev/public/README.md) for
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
export OPENREC_REPLAY_EPOCH_SECONDS="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["cutoff"])' "$split/split.json")"
export OPENREC_DATA_DIR="$split/train"
export OPENREC_MODEL_ROOT="$split/models"
export OPENREC_EVALUATION_SERVER=http://127.0.0.1:13579
export OPENREC_EVALUATION_WEB=http://127.0.0.1:12345
export DEMO_EXPOSURE_MODE=viewport
export REC_SERVER_JAVA_TOOL_OPTIONS="-XX:MaxGCPauseMillis=40 -Dcollector.fake-expose.enabled=false"

./deploy/start.sh standalone
./evaluation/run.sh standalone --split "$split" --output evaluation/.runtime/standalone
```

For Cluster, use the same environment variables and prepared split on the other host.

```bash
export OPENREC_REPLAY_RANK_MODEL=lr
./deploy/start.sh cluster
rank=(--rank-server http://127.0.0.1:8123 --rank-model "$OPENREC_REPLAY_RANK_MODEL")
./evaluation/run.sh cluster "${rank[@]}" --split "$split" --output evaluation/.runtime/cluster
```

Repeat the Cluster commands on fresh isolated deployments with `fm` and `lightgbm`.
Use a new output directory per run and copy the same validated model bundle for paired
analysis. The launcher selects the checkpoint and feature sidecar together and uses
a distinct model state directory per family. Historical Cluster startup omits the
live feature parity probe because it writes current-time events. Keep scheduled
writers stopped. Leave both replay variables unset for normal startup.

Bootstrap training uses seed 42 and the earlier internal feature split. The serving
snapshots use every training event strictly before the outer cutoff. Cache reuse
requires matching raw files, catalog, artifact checksums, seed, epochs, factor
dimension, AUC threshold and replay cutoff. Both exposure settings matter.
Viewport mode prevents automatic reporting when Popular or New arrivals render.
The JVM property disables synthetic impressions from the DAG. The evaluator never
sends browser feedback. Keep other clients away from these stores.

Use `--server` or `OPENREC_EVALUATION_SERVER` for the rec-server origin and
`--web` or `OPENREC_EVALUATION_WEB` for the Web Demo. The latter defaults to
`http://127.0.0.1:12345`. The runner checks the model manifest against the training
CSVs, verifies readiness, checks the Web Demo's backend and requires viewport mode.
For replay it checks the bundle and server clocks and verifies the graph version and
checksum before and after scoring For you. Set `SERVING_GRAPH_TOKEN` for a custom token.
Cluster also checks the rank-engine clock, active item family, checkpoint and feature
SHA-256 digests. Use an isolated rank origin connected to the evaluated rec-server.
The two checks cannot detect a change that is reversed between them.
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
base=evaluation/results/v0.2.3-dev/public
./evaluation/run.sh compare --board guess "$base/kuairand-lr.json" "$base/kuairand-fm.json"
./evaluation/run.sh compare --board guess "$base/kuairand-lr.json" "$base/kuairand-diversity.json"
```

For a DAG experiment, first enable and warm the candidate route on the isolated
deployment. Ensure the Web Demo's `ab` parameter selects that experiment. Substitute
its name for `trial`. Keep the remaining serving conditions fixed.

```bash
./evaluation/run.sh cluster "${rank[@]}" --split "$split" --board guess --experiment trial --output evaluation/.runtime/trial
./evaluation/run.sh compare --board guess evaluation/.runtime/cluster/summary.json \
  evaluation/.runtime/trial/summary.json
```

The comparison shows absolute changes per tab. It requires the same mode,
protocol, split including the case hash, K, timeout and tabs. Selecting one
tab for comparison requires its presence in both reports. Failures on the
selected tab block comparison. Preserve failed runs to assess reliability.
The scoring command exits with 0 on success, 1 for scored failures and 2 for
setup or input errors. A replay with a missing Cluster score or unexpected Standalone
score preserves the measured list and exits with 1. Comparisons reject mismatched
clocks and incomplete Cluster ranking. The legacy v0.2.2 service has no replay clock.
Its [diagnostics](results/v0.2.2/public/README.md) remain a separate protocol cohort.

### Check for silent node failures

After warmup capture only the scored window of the isolated rec-server. Use a unique
output directory and keep raw logs private.

```bash
start=$(date -u +%Y-%m-%dT%H:%M:%S.%NZ)
out=evaluation/.runtime/trace-run
./evaluation/run.sh cluster "${rank[@]}" --split "$split" --board guess --output "$out"
docker logs --since "$start" rec-server > "$out/server.log" 2>&1
./evaluation/run.sh traces "$out/summary.json" --log "$out/server.log" --output "$out/nodes.json"
```

The trace command checks the route, graph version, unique request IDs and case count.
It reports counts per node status, nearest-rank p99 and maximum queue plus execution
time, request deadline overruns and the number of affected lists. A non-success
node or exceeded deadline returns 1 even when fallback produced a valid HTTP response.
If the scoring command returns 1, still collect and inspect traces. No other traffic
may share this log window.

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
./evaluation/run.sh cluster "${rank[@]}" --split "$work/split" --save-lists --output "$work/cluster"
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

To reproduce the **legacy v0.2.2** controls on an isolated Cluster, set `rank.open=false`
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
`python3 -m unittest discover -s evaluation/tests -t .`.

## Rolling event-time evaluation

The [KuaiRand backtest](results/v0.2.3-dev/rolling/README.md) compares three
four-day target periods. Each uses exactly 13 days of earlier history.
The earlier windows also require `data/log_standard_4_08_to_4_21_1k.csv`.
Omit `--window` to reproduce the original May 5 split.

```bash
root="$PWD/evaluation/.runtime/rolling"
for day in 2022-04-27 2022-05-01 2022-05-05; do
    ./evaluation/run.sh public kuairand --raw ../experiments/data/raw/KuaiRand-1K \
        --window "$day" --output "$root/$day"
done
```

Use the [isolated deployment procedure](#evaluate-an-isolated-deployment) for
each day and setting. Point `split` at `$root/$day/split` and derive the replay
epoch and training directory from this split. Set the following variables before
Cluster startup. Use a fresh store per window. Keep the same CPU, graph,
validation gate and data throughout. Run LR, FM and LightGBM with both `absolute`
and `relative`, plus LightGBM alone with `drop-item-first`.

```bash
day=2022-04-27
policy=relative
family=lightgbm
split="$root/$day/split"
export OPENREC_REPLAY_EPOCH_SECONDS="$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["cutoff"])' "$split/split.json")"
export OPENREC_DATA_DIR="$split/train"
export OPENREC_DEFAULT_EVENT_TIME="$policy"
export OPENREC_MODEL_ROOT="$root/$day/models/$policy"
export OPENREC_REPLAY_RANK_MODEL="$family"
export DEMO_EXPOSURE_MODE=viewport
export REC_SERVER_JAVA_TOOL_OPTIONS="-XX:MaxGCPauseMillis=40 -Dcollector.fake-expose.enabled=false"
./deploy/start.sh cluster
```

Run the read-only parity check in a Python environment with the same rank-engine
and rec-algorithm dependencies and access to the isolated Redis instance.
It compares the Java-imported feature data with vectors rebuilt from historical
CSVs. It never activates a model. Use the mapped Redis port of that deployment.

```bash
PYTHONPATH="../rank-engine${PYTHONPATH:+:$PYTHONPATH}" REDIS_HOST=127.0.0.1 REDIS_PORT=6380 \
    python3 -m core.server.verify_replay \
    --data "$split/train" --model-root "$OPENREC_MODEL_ROOT"
```

After warmup, save each private run with its trace summary. Keep other requests
off this deployment during scoring. Use the isolated service origins.

```bash
out="$root/$day/scores/$policy-$family"
start=$(date -u +%Y-%m-%dT%H:%M:%S.%NZ)
./evaluation/run.sh cluster --split "$split" --server http://127.0.0.1:13579 \
    --web http://127.0.0.1:12345 --rank-server http://127.0.0.1:8123 \
    --rank-model "$family" --board guess --save-lists --output "$out"
docker logs --since "$start" rec-server > "$out/server.log" 2>&1
./evaluation/run.sh traces "$out/summary.json" --log "$out/server.log" --output "$out/nodes.json"
```

For a single controlled pair, pass `--time-control` to `paired`. This permits
different trained checkpoints only when the encoding changes and the serving input
hashes, graph, family, feature cutoff and other training settings match.
Ordinary `paired` retains the identical-bundle check. After collecting all 21
runs, aggregate them with the following commands.

```bash
./evaluation/run.sh paired "$root/$day/scores/absolute-lightgbm" \
    "$root/$day/scores/relative-lightgbm" --time-control --split "$split" \
    --output "$root/$day/relative-pair.json"
./evaluation/run.sh rolling --root "$root" --output "$root/summary.json"
```

The rolling command checks split and list hashes, recalculates scores, requires
complete ranked lists and rejects failed or missing trace summaries. It writes
only aggregate metrics and paired intervals. Retain private outputs separately.

The Cluster For you report includes drift and item cohorts when the rank manifest
provides the training feature cutoff. Compare all catalog entities at the inner
training snapshot and outer serving snapshot. Age and recency distributions
have a missing-history bucket followed by lower bounds of 0, 1, 3, 7, 14 and 30
days. Total variation is half the sum of absolute differences between bucket
shares. It ranges from 0 to 1. This measures snapshot change across entities,
independent of the exposure frequency of each item.

Item cohorts separate history already present, first observed between snapshots
and still missing. They refer to observed events, independent of publication time.
Micro recall divides cohort hits by cohort targets. A cohort with no targets has
no defined recall. Main Recall@K continues to average over evaluation cases.

## Hourly news replay

See the [EB-NeRD API comparison and mixed workload](results/v0.2.3-dev/news/README.md)
for the hourly protocol, Elasticsearch item updates, freshness features and profile
recommendations. The [incremental refresh study](results/v0.2.3-dev/news/delta.md)
compares three live rankers on the same inserts and tests the optional `news-live`
timeouts under concurrent writes. The independent New and Hot tab results use a
separate protocol.

## Cluster strategy replays

The [strategy report](results/v0.2.3-dev/strategies/README.md) uses For you
at K = 10. Keep the normal service configuration for live traffic. Run these
commands inside the distribution checkout with the rank-engine training
dependencies and a separate, disposable deployment. Keep source datasets
and all private outputs out of version control.

### Prepare the training and serving inputs

For each KuaiRand date in `2022-04-21 2022-04-27 2022-05-01 2022-05-05`,
use a fresh work directory. The first date is a held-out strategy check.
For news use `$root/news`, the EB-NeRD adapter above, `--horizon 21600`
and the explicit diagnostic bootstrap gate of zero. Always use the matching
cutoff, including for the Java service and rank-engine.

```bash
root="$PWD/evaluation/.runtime/strategies"
day=2022-04-27
work="$root/$day"
./evaluation/run.sh public kuairand --window "$day" --raw ../experiments/data/raw/KuaiRand-1K --output "$work"
split="$work/split"
export OPENREC_REPLAY_EPOCH_SECONDS="$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["cutoff"])' "$split/split.json")"
export OPENREC_DATA_DIR="$split/train" OPENREC_MODEL_ROOT="$work/bundle"
export OPENREC_DEFAULT_EVENT_TIME=absolute OPENREC_REPLAY_RANK_MODEL=lr
export PYTHONPATH="$PWD/../rec-algorithm${PYTHONPATH:+:$PYTHONPATH}"
python3 -m tool.build_default_artifacts --data "$split/train" --model-root "$work/bundle" --min-auc 0.70
python3 -m tool.train_replay_rank --data "$split/train" --parent "$work/bundle" --output "$work/pit"
mkdir -p "$work/scores"
```

Use the base bundle for startup and the same replay isolation and exposure
settings as in [rolling evaluation](#rolling-event-time-evaluation).
Keep the sampled bundles out of the bootstrap cache. Check them separately
with `python3 -m core.server.verify_replay`. Both objectives use the same serving tables and
feature sidecar. The training cutoff in the LightGBM manifest is the last
fitting decision. The parent cutoff remains valid for the other rankers.

### Apply one trial to an isolated service

Record the base Standalone run before Cluster trials. Use the test deployment's
own ports, token and rank container name. Graph changes apply to the default
item route of this deployment. Load one matched pair of files per trial,
verify the active checksums and wait for readiness before timing. The example
uses the CPU rank-engine image and a disposable writable container layer.

```bash
server=http://127.0.0.1:13579
rank=http://127.0.0.1:8123
web=http://127.0.0.1:12345
graph=wide
objective=lambdarank
model="$work/pit/$objective"
python3 -m evaluation.strategies.policies "$graph" --output "$work/$graph.json"
dest=$(docker exec rank-engine mktemp -d /tmp/openrec-replay.XXXXXXXX)
docker cp "$model/rank/item/lightgbm/." "rank-engine:$dest/"
curl -fsS "$rank/model/load" -H 'Content-Type: application/json' \
    --data "{\"type\":\"lightgbm\",\"model\":\"$dest/lightgbm.txt\",\"feature\":\"$dest/lightgbm.features.json\"}"
curl -fsS "$server/internal/serving-graph" -H 'Content-Type: application/json' \
    -H "X-OpenRec-Token: ${SERVING_GRAPH_TOKEN:?set the isolated graph token}" \
    -H "X-Graph-Version: $graph" --data-binary "@$work/$graph.json"
```

Before scoring check `/ready` for a ready item route, then warm the first
40 users through the Web Demo. Exclude all warmup traffic from the trace.
The runner checks the graph, ranker, feature hashes and clock at both ends.

```bash
out="$work/scores/$graph-pit-$objective-lightgbm"
start=$(date -u +%Y-%m-%dT%H:%M:%S.%NZ)
./evaluation/run.sh cluster --board guess --save-lists --split "$split" --model-root "$model" \
    --server "$server" --web "$web" --rank-server "$rank" --rank-model lightgbm --output "$out"
docker logs --since "$start" rec-server > "$out/server.log" 2>&1
./evaluation/run.sh traces "$out/summary.json" --log "$out/server.log" --output "$out/nodes.json"
```

The policy generator writes a new file without publishing it. Reuse the same
file for all models on that graph. For `default` use the unmodified
`../rec-server/server/src/main/resources/item_graph.json` with version
`default`. Use `$work/bundle` and the regular LR files for LR trials.
Keep the initial Standalone route unchanged. Store each run under `scores/`.

| Directory prefix | Rankers | Retrieval and list policy |
|---|---|---|
| `standalone` | none | Original graph and rank bypass |
| `default` | lr, lambdarank | Original graph |
| `quality` | lr, binary, lambdarank | Compact pool and score order |
| `balanced` | lr, binary, lambdarank | Compact pool with soft category cap and two exploration slots |
| `reach` | lr, lambdarank | Larger item CF and hot sources, up to 1,500 scores |
| `wide` | lr, binary, lambdarank | User CF up to 1,000, total ranking budget 1,350, balanced list rule |

Use suffix `-bundle-lr` or `-pit-<objective>-lightgbm` for Cluster. With all
five windows complete, run the aggregate check below. A graph with a failed
node, any fallback, different serving inputs or an incomplete list fails the
comparison. Use the ordinary per-run reports to inspect those failures.

```bash
python3 -m evaluation.strategies --root "$root" --output "$root/summary.json"
```

The optional `--pools` diagnostic requires an observer in an isolated test
build. Immediately after each non-warmup item graph, capture the user ID and
ordered `combineItems` IDs before truncation as one comma-separated line per
case. Use the public adapter's comma-free IDs, clear the private capture after
warmup and store it at `$out.candidates`. This observer is absent from the
shipped service. Never publish request IDs, candidate lists or trace logs.

### Check the serving cost separately

Run the clean build on the May 5 split. The command uses the direct item
API with ten cards, no search, a 5 s client timeout and 100 warmup requests
per level. It reports successful full-list QPS, response outcomes and
latency percentiles. Use `--concurrency 8 16 --repeats 1` for short sweeps.
Omit both rank flags for Standalone. The check uses the frozen history and
does not run continuous ingestion or measure the saturation point.

```bash
python3 -m evaluation.serving.pressure cluster --split "$split" --model-root "$model" \
    --server "$server" --rank-server "$rank" --rank-model lightgbm \
    --concurrency 16 --repeats 6 --output "$work/wide-pressure.json"
python3 -m evaluation.strategies.policies guard --graph "$work/wide.json" --output "$work/wide-guard.json"
```

The optional guard raises the blacklist node budget to at least 50 ms.
Publish that file to the isolated deployment and repeat with a new output.
Use the same budget on all controls. Keep the original failures visible.
Discard the disposable deployment and its private model state after the trial.
