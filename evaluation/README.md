# Evaluate OpenRec's three item recommendation tabs

Use [OpenRec v0.2.2](results/v0.2.2/tabs/README.md) as the reference for the
**same tab and deployment mode**. Score everything the user receives, in display
order. A new recall method, model or allocation rule earns its place by improving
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

## Prepare the snapshot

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

```bash
split="$PWD/evaluation/.runtime/split"
export OPENREC_DATA_DIR="$split/train"
export OPENREC_MODEL_ROOT="$split/models"
export OPENREC_EVALUATION_SERVER=http://127.0.0.1:13579
export OPENREC_EVALUATION_WEB=http://127.0.0.1:12345
export DEMO_EXPOSURE_MODE=viewport
export REC_SERVER_JAVA_TOOL_OPTIONS="-XX:MaxGCPauseMillis=40 -Dcollector.fake-expose.enabled=false"

./standalone/start.sh
./evaluation/run.sh standalone --output evaluation/.runtime/standalone
```

For Cluster, use the same environment variables and prepared split on the other host.

```bash
./cluster/start.sh
./evaluation/run.sh cluster --output evaluation/.runtime/cluster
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
base=evaluation/results/v0.2.2/tabs
./evaluation/run.sh compare "$base/standalone-2.json" evaluation/.runtime/standalone/summary.json
./evaluation/run.sh compare "$base/cluster-1.json" evaluation/.runtime/cluster/summary.json
```

For a DAG experiment, first enable and warm the candidate route on the isolated
deployment. Ensure the Web Demo's `ab` parameter selects that experiment. Substitute
its name for `trial`. Keep the remaining serving conditions fixed.

```bash
./evaluation/run.sh cluster --board guess --experiment trial --output evaluation/.runtime/trial
./evaluation/run.sh compare --board guess evaluation/.runtime/cluster/summary.json \
  evaluation/.runtime/trial/summary.json
```

The comparison shows absolute changes per tab. It requires the same mode,
protocol, split including the case hash, K, timeout and tabs. Selecting one
tab for comparison requires its presence in both reports. Failures on the
selected tab block comparison. Preserve failed runs to assess reliability.
The scoring command exits with 0 on success, 1 for scored failures and 2 for
setup or input errors.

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
