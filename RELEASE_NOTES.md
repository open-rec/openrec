# OpenRec v0.2.1

Released on 2026-12-26. This patch protects user data on invalid writes, restores user
ranking and makes index and model updates recoverable.

Download the OpenRec source archive and use `scripts/release/checkout-components.sh` to
fetch the seven [pinned components](https://github.com/open-rec/openrec/blob/v0.2.1/release/COMPONENTS.md). The optional [model bundle](https://github.com/open-rec/model/releases/tag/v0.2.1)
uses bootstrap build 19. See the [validation record](https://github.com/open-rec/openrec/blob/v0.2.1/release/VALIDATION.md) for test coverage.

## Changes since v0.2.0

- Push endpoints reject null commands, enum ordinals and invalid batches before storage writes.
  Omitting `cmd` still means INSERT. Use a named DELETE to remove an entity.
- User recommendations use descending fused scores before operation rules and truncation.
  Graph activation validates operation names. Older user graphs using `UserOperationRule`
  still resolve to the default pass-through rule.
- Rank failures and incomplete score batches preserve recall results and leave `rankScore`
  unset. A successful score of zero remains visible.
- Cumulative and training readers respect envelope milliseconds. DELETE wins exact ties.
  Second-based labels include all mutations in the cutoff second. Online features defer
  future events until a snapshot reaches their event time. Invalid event values count as zero.
- Bootstrap recall and sequence imports validate draft indexes before switching. Daily sequence
  publication seals and counts all scenes, then updates their aliases together. Identical active
  retries skip writes. A changed input or a legacy index without a checksum requires a new revision.
- Model rollback selects the previous distinct successful activation. The console confirms
  the target scene and version. Pending loads are reconciled with the runtime after an
  interrupted response or local write.
- The console updates FastAPI, Starlette, Vite and source-map-js. Rebuild the console image.
- The Web Demo's hot and new tabs fetch active Elasticsearch recall data through a
  token-protected rec-server endpoint. Set the same `SERVING_GRAPH_TOKEN` on both services.
- Daily sequence checks verify every scene in the published batch. Unchanged scenes can
  retain their prior versions.
- Daily probes use dataset samples or a supplied run configuration. Alias checks run even
  when the online probe is skipped. Bootstrap and daily checks no longer delete exposures.

## Upgrade

1. Pause publishers and daily DAGs. Back up graphs, DAG configs, console data, rank-engine
   state, retained models, Elasticsearch indexes and streaming checkpoints.
2. Use the complete [manifest](https://github.com/open-rec/openrec/blob/v0.2.1/release/openrec.json) and JDK 21. Rebuild the Java services,
   SDK, plugins, algorithm wheel, runner and control plane. Install rank-engine before the
   console so `GET /model/current/{target}` is available. Restart the console before
   enabling daily DAGs. Avoid mixed versions during publication.
3. Preserve bootstrap build 19 and catalog 18. No wire schema change or weight conversion
   is required. Rebuild affected feature state from retained history if bad values have
   already been checkpointed. Use a fresh revision for affected offline output.
4. Check [daily probes and activation](https://github.com/open-rec/openrec/blob/v0.2.1/cluster/README.md). A sample override can be supplied
   as `{"probe":{"userId":"qa","scene":"home","query":"books"}}`. Confirm the sample
   has data for the enabled channels. A null probe explicitly skips the online portion.
5. Refresh the model view to resolve any pending load. If the runtime never received it,
   restore connectivity and retry that same deployment. Verify runtime and history before
   allowing further switches. Existing user and item models have independent histories.

## Deployment notes

Run the example stack on an isolated network. Replace sample credentials before sharing an
environment. Only load trusted model files and plugins. Review third-party dependencies
and base images for your deployment. The source release does not include prebuilt OCI images.

## Monitoring limitation

The console proxies HTTP dashboard queries. Grafana Live WebSocket upgrades through
`/grafana/api/live/ws` returned HTTP 400 in both deployment modes during local acceptance.

## Rollback

Pause jobs and resolve any ambiguous activations first. Inspect actual model paths and serving
aliases after timeouts. Restore the matching v0.2.0 component set, saved state and prior indexes
as a unit. Keep prior checkpoints and artifacts until the new deployment passes acceptance.
A legacy concrete Elasticsearch index is removed during conversion to an alias. Retain its
backup for reversal. The [changelog](https://github.com/open-rec/openrec/blob/v0.2.1/CHANGELOG.md) records earlier releases.
