# Item recommendation quality

Measure how well the final list recovers future clicks on previously unseen items.
The [v0.2.2 serving baseline](results/v0.2.2/README.md) uses a fixed synthetic cohort.
For throughput and latency use the [performance benchmark](../benchmark). Dataset-specific
research and candidate-ranking comparisons live in [experiments](https://github.com/open-rec/experiments).

## Run the offline reference

Use Python 3.10+ from the distribution root. These commands need no services or extra packages.

```bash
./evaluation/run.sh prepare
./evaluation/run.sh popularity --output evaluation/.runtime/popularity
```

Preparation creates a new directory under `evaluation/.runtime/split`. It refuses to replace
an existing split. Reuse that split across runs. For another dataset, supply a new `--split`
directory, a `--data` directory with [OpenRec CSVs](../data) and an explicit `--cutoff` in
Unix seconds. Use the same `--split` for scoring. Keep the raw inputs and generated data private.

The popularity reference counts training clicks per scene, breaks ties by ascending item ID,
and skips items a user has already encountered in that scene. It never reads test labels to
choose results.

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
export REC_SERVER_JAVA_TOOL_OPTIONS="-XX:MaxGCPauseMillis=40 -Dcollector.fake-expose.enabled=false"

./standalone/start.sh
./evaluation/run.sh standalone --output evaluation/.runtime/standalone
```

For Cluster, use the same environment variables and prepared split on the other host.

```bash
./cluster/start.sh
./evaluation/run.sh cluster --output evaluation/.runtime/cluster
```

Startup builds the model bundle from the training snapshot. All scoring commands default
to K = 10. Adjust `--k` and the fixed search `--query` (default `item`) for your application.
Do not derive the query from a held-out item. The server address must be set explicitly
with `--server` or `OPENREC_EVALUATION_SERVER`. Never point this runner at a production API.

To score a previous release, run the evaluator from the development checkout with
`--distribution-root /path/to/workspace/openrec` pointing at the deployed release's source
and `--model-root` pointing at its matching bootstrap bundle. The runner verifies the local
input hashes, catalog and generated artifacts with the sibling rec-algorithm before checking
the server's warmed item route. The manifest describes the selected local checkout.
Verify the remote deployment uses the same snapshot and code. The API cannot attest to these.

## Protocol · item-click-v1

- The sample cutoff is **2026-08-19 00:00 UTC**. Events before the cutoff enter training.
  Later events, including ties at the cutoff, stay outside training.
- Keep users registered before the cutoff. Replace a later login timestamp with registration
  time. Keep active items published and last modified before the cutoff and unexpired at it.
  This conservative rule drops later edits because the CSV has no historical item snapshots.
  Treat remaining profile fields as static. Custom exports must supply point-in-time attributes.
- Each returning user/scene pair with at least one new clicked item contributes one request.
  Use distinct clicked items never seen in any prior event for that pair. Exclude the first
  training click's pair used by startup checks. This measures discovery for returning users.
  Cold start and repeat consumption need separate protocols.
- Request the default graph once per case with no retries, in sorted scene/user order.
  The request contains no held-out IDs. Validate unique, in-scene IDs, finite scores and
  the mode's rank-score contract just as in the item benchmark.
- Each pair has equal weight. Precision divides hits by K, including short lists. Recall
  divides by relevant items. Hit rate measures any hit. MRR uses the reciprocal rank of
  the first hit. NDCG uses binary gains with log-base-two discounts and an ideal list of
  up to K relevant items. Diversity is the fraction of unordered returned pairs with distinct
  categories, zero for fewer than two results. Coverage divides distinct returned items by
  the entire eligible catalog size. These logged clicks do not establish causal lift.

## Outputs and comparisons

Each run writes a new `summary.json` and `report.md` with aggregate metrics, input hashes
and outcomes. The split contains user IDs and labels. Keep it out of version control.
A failed response scores zero and remains in the denominator. Exit codes are 0 for a
complete run, 1 for scored runs with failures and 2 for setup or input errors.

```bash
./evaluation/run.sh compare evaluation/results/v0.2.2/standalone-2.json \
  evaluation/.runtime/standalone/summary.json
```

Compare complete runs only. The mode, K, query, timeout, split and holdout case hash must
match. The report shows absolute changes. Keep other variables fixed when comparing
algorithms. Run the offline tests with `python3 -m unittest discover -s evaluation -t .`.
