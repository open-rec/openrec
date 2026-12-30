# OpenRec v0.2.7

## Edit and validate recommendation graphs

In the console, open **Online A/B experiments** and select an item or user
Runtime. Add a recall component, give it a unique channel name and choose a
compatible index. For example, use the I2I component twice to retrieve
candidates from ItemCF and content similarity with separate budgets.

The editor uses the component contracts from rec-server. The server checks
port names, types, dependencies and channel references before accepting a
graph. An invalid graph or a failed publication probe leaves the previous
graph in use. The console records catalog definitions and publication
history in SQLite on Standalone and PostgreSQL on Cluster.

## Run the same application on desktop and mobile

Both deployments now start from the distribution root with
`./deploy/start.sh standalone` or `./deploy/start.sh cluster`. The responsive
[Web Demo](https://github.com/open-rec/openrec/blob/v0.2.7/web/docs/usage.md)
lets you switch users, inspect recommendations and send feedback on a phone
or a desktop. Standalone uses the sample snapshots and runs without Kafka.
Cluster adds streaming projections, offline workflows and online ranking.

## Configure item and user ranking independently

Rank-engine accepts explicit user or item candidates. Select models for
each target in `conf/models.yaml` or with environment overrides. Both
defaults are LR. Cluster uses PostgreSQL to share active revisions and
shared storage for model files. A replica verifies an updated model before
activation. Review the [synchronization rules](https://github.com/open-rec/rank-engine/blob/v0.2.7/docs/operations.md#replica-synchronization)
before changing storage backends.

Spark jobs and publishers now share the `spark` package. Java, Go and Python
SDKs check response envelopes against common fixtures. The recommendation
API, Kafka mutation envelope, feature catalog 19 and bootstrap build 21
remain compatible.

## Model security

Load only trusted model artifacts and restrict write access to model storage
and the management APIs. The [LightGBM advisory GHSA-fhjh-xqqj-cjf5](https://github.com/advisories/GHSA-fhjh-xqqj-cjf5)
covers SHAP predictions on untrusted text models through LightGBM 4.7.0.
The OpenRec scoring paths do not request SHAP contributions. The advisory
listed no patched release at validation time.

## Upgrade and rollback

1. Pause publishers and drain experiment outboxes. Back up database state,
   models, checkpoints, deployment settings and input data. Stop v0.2.6
   with the scripts from its own checkout. Preserve persistent volumes.
2. Check out v0.2.7 in a fresh workspace, run
   `./scripts/release/checkout-components.sh` and rebuild the
   [pinned components](https://github.com/open-rec/openrec/blob/v0.2.7/release/COMPONENTS.md).
   Replace the old launcher paths in automation. Keep the previous cluster
   identity and credentials. OpenRec supplies `openrec-es` by default.
3. Update all serving replicas before publishing a new topology. Preserve
   the active model records during the first database synchronization.
   Check both targets, active model revisions, experiment plans and
   recommendation readiness before restoring traffic.

For rollback, pause writers and restore compatible graphs. Stop v0.2.7
using `./deploy/stop.sh standalone --with-storage` or
`./deploy/stop.sh cluster`. Restore the previous checkout with its matching
component versions, volumes, metadata and model files. Verify the active
graphs and both ranking targets before resuming traffic.

See the [validation record](https://github.com/open-rec/openrec/blob/v0.2.7/release/VALIDATION.md)
and the [CPU model bundle guide](https://github.com/open-rec/openrec/tree/v0.2.7/model).
