# OpenRec models and feature catalog

[Feature definitions](feature/catalog) · [Model lifecycle](#global-features-and-runtime-releases) · [Recall tables](#recall-naming-contract) · [Initialization](../docs/initialization.md)

OpenRec owns the canonical catalog, bootstrap format and release assets. The
[algorithm component](https://github.com/open-rec/rec-algorithm) builds models and retrieval
tables from the raw files under `data/test/`. Runtime versions trained in a cluster stay in
the shared model volume.

## Event time and checkpoint compatibility

Bootstrap build 21 uses catalog 19 and records the event-time policy in `default.manifest.json`.
The default is `absolute`. For a controlled replay set `OPENREC_DEFAULT_EVENT_TIME=relative`
or `OPENREC_DEFAULT_EVENT_TIME=drop-item-first` before preparing the bundle. Use a separate
model root for each policy. The [rolling evaluation](../evaluation/README.md#rolling-event-time-evaluation)
explains why the default remains unchanged. The fitted feature space stores the encoder
kinds in schema 3. Deploy the matching rec-algorithm and rank-engine together. New readers
can still load individual schema 1 and 2 checkpoints. Startup rebuilds older bootstrap
bundles, reusing verified recall files where possible. Keep backups of custom models.

## Build and reuse

Run these commands from the **distribution root** after `./scripts/release/checkout-components.sh`.
Both startup scripts automatically check and reuse a matching bundle or generate it on CPU.
You can prepare just the model files with `./init/tools/ensure-model-artifacts.sh`.

For stable releases starting with v0.2.2, optionally run `python3 model/bundle.py download`
before the first start to install the prebuilt CPU bundle. The downloader uses the version
from `VERSION`, fetches the matching ZIP and SHA-256 from the OpenRec release, and checks
all outputs against the sample data and catalog before installation. Development checkouts
build locally or install an archive explicitly. Only install trusted model files.

```bash
# Package the validated sample bundle, including optional title vectors when present.
python3 model/bundle.py pack
# Install into a fresh directory without changing an existing deployment.
export OPENREC_MODEL_ROOT="$PWD/.runtime/alternate-model"
python3 model/bundle.py install "dist/openrec-model-$(cat VERSION).zip"
```

The installer accepts an identical bundle and refuses to overwrite existing rank or recall
directories. To reuse a v0.2.1 checkout, copy its `rank/`, `recall/` and `default.manifest.json`
into a fresh model root. Leave `feature/catalog/` in the distribution. The next startup checks
the inputs, build version and hashes. Keep custom datasets in their own `OPENREC_MODEL_ROOT`.
Local builds can replace stale files in the selected directory.

## Layout

The catalog and tools are tracked in this distribution. The generated manifest, rank
and recall files form a single bundle. The original [v0.2.1 model checkout](https://github.com/open-rec/model/tree/v0.2.1)
remains available for earlier distributions. Rebuild the bundle to change its contents.

```text
default.manifest.json                  # raw-input and output SHA-256 contract
feature/catalog/
├── feature.catalog.json               # implementation-independent canonical feature registry
├── catalog.schema.json                # machine-readable catalog format
├── validate_catalog.py                # catalog and fitted-sidecar compatibility validation
└── README.md                           # ownership and compatibility rules
rank/{item,user}/{lr,fm,lightgbm}/
├── {model}.pth / lightgbm.txt          # model weights
├── {model}.manifest.json              # evaluation and provenance
├── {model}.features.json              # fitted encoding contract
├── user_feature.csv                   # frozen user values for this model
└── item_feature.csv                   # item targets only
recall/item/
├── content_i2i.csv
├── item_cf_i2i.csv
├── user_cf_u2i.csv                     # candidate items, despite user triggers
├── item_seq_emb.csv
├── item_title_emb.csv                 # Qwen3 title vectors
├── text_search.csv                    # scene,item,text BM25 documents
├── hot.csv
└── new.csv
recall/user/
├── user_cf_u2u.csv                     # scene,left_user,right_user,score
├── content_u2u.csv                     # same U2U schema
├── user_als_u2u.csv                    # scene,left_user,right_user,score
├── user_als_emb.csv                   # scene,user,vector; local ALS factors
└── text_search.csv                    # scene,user,text BM25 documents
```

Each `rank/{target_type}/{model_type}` directory is a self-contained default rank release.
Its fitted sidecar defines column order, vocabularies, scaling and input dimension. Feature CSVs
hold actual entity values; identical default snapshots are copied into each model release so future
model-specific snapshots can evolve independently. `RedisFeatureTask` uses the item LR snapshots.

Recall directories are classified by **candidate entity**, not trigger type.
The vector CSVs use the following algorithms:

- `recall/item/item_title_emb.csv`: real language-model vectors;
  the default is Qwen3-Embedding-0.6B (1024 dimensions). Query text must be encoded using
  the same model/revision and query instruction; the reusable Python encoder is available,
  and rec-server can call a configured embedding endpoint online; there is no fixed query CSV. The previous duplicate
  hash-based item query CSV is removed.
- `recall/user/user_als_emb.csv`: normalized 10-dimensional implicit-ALS user factors,
  distinct from `user_als_u2u.csv`, which contains precomputed similar-user edges.

For sequence recall, the existing bootstrap `item_seq_emb.csv` still uses its legacy hash fallback;
the Spark sequence job uses Word2Vec. Correcting that separate bootstrap fallback is deferred.

The optional online `query_title_emb` channel uses Qwen3-Embedding-0.6B (1024D).
With `EMBEDDING_ENABLED=true`, the shared initializer loads `item_title_emb.csv` into the global
`query-title-emb-index` alias; rec-server encodes query text through vLLM.
Startup first checks sampled online document vectors against this bundle.
The historical Music CRS experiment uses Qwen3-Embedding-8B (4096D); those vectors
must not be mixed with this bootstrap index. Historical experiment caches keep their
upstream `query_embeddings.npy` filenames. `text_search.csv` files contain searchable documents.

Build version 20 supports local validation from the distribution root.

```bash
PYTHONPATH=../rec-algorithm python3 ../rec-algorithm/tool/check_default_artifacts.py \
  --data data/test --model-root model
python3 model/feature/catalog/validate_catalog.py
python3 model/feature/catalog/publish_catalog.py --check
```

Generating new title vectors requires the rec-algorithm text dependencies and a model
selected by `OPENREC_TEXT_EMBEDDING_MODEL` (default `Qwen/Qwen3-Embedding-0.6B`).
Set `OPENREC_MODEL_CACHE` to the operator-managed model cache; model paths are not hardcoded.
A verified v16-to-v17 migration only renames files and requires no model inference.

The build uses the first 80% of event time as frozen feature history and the final 20% as rank
labels. A clicked impression's preceding expose remains in feature history but is not treated as a
negative training label. User ranking derives positives from users sharing positive item behaviour
and balances them with non-cooccurring user pairs. Both sides use the persisted UserFeature space;
the sidecar's `target_type` tells serving whether candidate vectors are Item or User vectors.
Training restores the best temporal-validation checkpoint and Item LR/FM/LightGBM must pass AUC 0.70 before
the staged bundle is validated and its files are promoted. Recall
generation produces `item_cf_i2i`, `content_i2i`, `user_cf_u2i`, semantic-hash `item_seq_emb`, hot, and new
tables, plus user CF/content/ALS neighbor tables, Qwen title vectors, ALS user vectors,
and item/user text-search documents from the same inputs.

Regenerating the default bundle from different raw inputs makes the old bundle stale according
to its manifest. Routine cluster training does not overwrite these defaults or write back to Git.

## Global features and runtime releases

The `feature/catalog` directory contains reviewed source metadata. `rank/` and
`recall/` hold generated default artifacts. The packaged copies in rec-algorithm and data-processor
must match the canonical catalog; check or synchronize them from the distribution root.

```shell
python3 model/feature/catalog/publish_catalog.py --check
# After changing and validating the canonical definitions:
python3 model/feature/catalog/publish_catalog.py
```

rec-algorithm's `algorithm/feature/definitions/{lr,fm,lightgbm}.feature-set.json` declare each family's
implemented capabilities and default feature selection. rec-console selects a supported subset
for each training run. Feature engineering, new model adapters, historical backfills and aligned
online/offline computation remain engineering work; selecting a feature does not implement it.

The cluster training path is rec-console → Airflow → rec-algorithm Spark job → offline trainer.
Spark prepares samples distributively; LR/FM use PyTorch and LightGBM uses its native CPU learner. Evaluated
versions are written to the shared `openrec-model-artifacts` volume under
`/models/releases/{target_type}/{scene}/{version}`, with weights, fitted encoders, feature
selection, definition fingerprints, evaluation results and checksums. These runtime versions are
separate from the distribution bootstrap models. Training can finish while rank-engine is stopped.

Publication is an explicit rec-console operation; rank-engine only loads and scores the retained
version. Training never activates a model automatically. Changing the selected features requires
another training run. Moving training between services does not itself change feature semantics
or artifact formats, so compatible default weights and fitted sidecars need not be regenerated.
See [catalog compatibility rules](feature/catalog/README.md) before changing feature definitions.


An installed bundle may predate additive catalog updates. Passing
`feature/catalog/validate_catalog.py` validates its selected definitions; it does
not mean the whole bundle is current. The distribution's
`ensure-model-artifacts.sh` checks catalog provenance, build version and input
hashes before reuse. The current bootstrap builder selects only features actually
materialized in the CSV snapshots and records that subset in model manifests;
new session/context/commerce declarations are not silently trained as zeros.
Regenerate defaults through that script instead of editing checkpoints or hashes.

## Reproducing startup acceptance

Clean runners build the bootstrap bundle from `data/test`. Local startup may reuse an installed bundle.
Matching input hashes does not imply that separately trained LR/FM checkpoints are byte-identical;
the default builder fixes the validation split but does not fix all PyTorch training randomness.
Record the bundle's output hashes when comparing local and CI recommendations.

Final top-N membership can change across valid bundles. Recall availability is checked using
rec-server's pre-selection `recallDiagnostics`, not by requiring all channel labels in the final
results. Keep the failing bundle for regression checks instead of editing weights or recall tables
to force particular items into the result. The Java 21 migration changes application/engine
runtimes, not the requirement to deploy each model together with its matching feature sidecars.

## Recall naming contract

CSV basenames and Airflow algorithm IDs use underscores. Airflow writes Hive tables as
`openrec.recall_{algorithm}` (user text search uses `openrec.recall_user_text_search`). The publisher maps these to the graph's serving `tableName`:

| CSV (under `recall/`) | Airflow algorithm | Graph tableName | Graph recallType |
| --- | --- | --- | --- |
| item/hot.csv | hot | hot | hot |
| item/new.csv | new | new | new |
| item/item_cf_i2i.csv | item_cf_i2i | item-cf-i2i | item_cf_i2i |
| item/content_i2i.csv | content_i2i | content-i2i | content_i2i |
| item/user_cf_u2i.csv | user_cf_u2i | user-cf-u2i | user_cf_u2i |
| item/item_seq_emb.csv | item_seq_emb | item-seq-emb | item_seq_emb |
| item/item_title_emb.csv | query_title_emb | query-title-emb | query_title_emb |
| item/text_search.csv | text_search | item-search | item_search |
| user/user_cf_u2u.csv | user_cf_u2u | user-cf-u2u | user_cf_u2u |
| user/content_u2u.csv | content_u2u | content-u2u | content_u2u |
| user/user_als_u2u.csv | user_als_u2u | user-als-u2u | user_als_u2u |
| user/user_als_emb.csv | offline only | — | — |
| user/text_search.csv | text_search (target_type=user) | user-search | user_search |

Ordinary recall uses `openrec-recall-{tableName}-active`; sequence vectors use the per-scene
`{scene}-item-seq-emb-index` alias. `query_title_emb` uses the global title-vector index and is
excluded from the default item daily DAG. GPU deployments can explicitly enable the
query provider and add `query_title_emb` to the published DAG configuration. Query and candidate vectors must share the exact model
and preprocessing recipe. User embedding serving consumes precomputed U2U edges, despite
the graph node being named EmbeddingNode.

The item/user text document snapshots are named `text_search.csv` in build v17.
The graphs use `item_search` and `user_search` channels, with separate `item-search` and `user-search`
serving tables. Standalone and cluster initialize both tables from these model CSVs. The Qwen-only manifest is no longer emitted or required.

## Manifest scope

`default.manifest.json` schema v1 / build v20 covers 39 required files: 27 rank
artifacts and 12 recall CSVs. A language-enabled bundle includes
`item_title_emb.csv` and records 40 outputs. It records raw-input hashes,
feature catalog identity, feature cutoff and output hashes. `created_at` and `source`
describe the bundle build; older migrated bundles may additionally record `layout_migration`.

Each of the six rank manifests references its model and fitted feature file relative to its own
model-family directory, and records feature identity, dimensions and evaluation results.
The default manifest provides the checkpoint checksums. Recall artifacts currently share the
bundle-level input/output hash contract; a complete per-algorithm parameter/provenance schema
has not yet been added. No Qwen-specific manifest is required or generated.

## Current recall inventory

Counts below describe the language-enabled build-19 bundle for `openrec/data/test`. Entity keys are scoped by
`scene`; the same user may appear in multiple scenes. Vector values are finite and L2-normalized.

| File under `recall/` | Schema | Rows | Vector dimension |
| --- | --- | ---: | ---: |
| item/content_i2i.csv | scene,left_item,right_item,score | 200000 | — |
| item/item_cf_i2i.csv | scene,left_item,right_item,score | 5860 | — |
| item/user_cf_u2i.csv | scene,user,item,score | 18913 | — |
| item/hot.csv | scene,item,score | 5353 | — |
| item/new.csv | scene,item,score | 6000 | — |
| item/item_seq_emb.csv | scene,item,vector | 10000 | 10 |
| item/item_title_emb.csv | scene,item,vector | 10000 | 1024 |
| item/text_search.csv | scene,item,text | 10000 | — |
| user/content_u2u.csv | scene,left_user,right_user,score | 530750 | — |
| user/user_cf_u2u.csv | scene,left_user,right_user,score | 40550 | — |
| user/user_als_u2u.csv | scene,left_user,right_user,score | 530750 | — |
| user/user_als_emb.csv | scene,user,vector | 10615 | 10 |
| user/text_search.csv | scene,user,text | 10615 | — |

Item text-search documents concatenate `title/category/tags`; user documents concatenate
`name/gender/country/city/tags`, omitting missing fields. User recall entities are scoped by
positive interactions (`click`, `collect`, `buy`) in each scene. The local ALS edge scores
are cosine similarities of the vectors in `user_als_emb.csv`. Neighbor tables contain no
self-edges or duplicate scene/left/right keys. These are data integrity properties, not a
new measurement of recommendation quality.

Since build v18, the bundle omits `item_content_emb.csv` from the default bundle to reduce download size.
The generator can still produce it explicitly with `--include-content`; it is not a default
required artifact. The standard CPU asset excludes the optional title vectors.
