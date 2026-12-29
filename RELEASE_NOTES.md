# OpenRec v0.2.6

## Restore published configurations after restart

Standalone now saves the serving runtime and console history in separate
SQLite volumes. Both services recover their state after container recreation.
Standalone keeps its direct Redis writes and Elasticsearch recall snapshots.
It runs without Kafka and retains diagnostic A/B observations in memory.

## Run two application replicas in Cluster

Cluster stores runtime revisions, publication history and A/B configuration in
a dedicated PostgreSQL database. The default starts one instance of each service.
On a fresh deployment, set `OPENREC_HA=true` when running `./cluster/start.sh`
to start two instances each of rec-server, rank-engine and rec-console. HAProxy
routes requests on the usual ports. The rankers verify shared model releases
and each server executes a local copy of its serving graph.

An update with a stale generation returns HTTP 409. Check the latest state before
retrying. The console shows how many recommendation instances have applied an
experiment plan. Wait for all replicas before collecting a comparison. Each
server keeps its own experiment outbox for delivery after a Kafka outage.
Prometheus checks each replica separately.

See [deployment and recovery](https://github.com/open-rec/openrec/blob/v0.2.6/docs/reliability.md)
for application health checks, optional admission limits and recovery steps.
A failed process can interrupt requests until the gateway detects it. This
single-host example does not replicate the host, gateway or database.

## Upgrade and rollback

1. Stop publishers, preserve reports and drain pending delivery. Back up
   console state, model storage, overrides, persistent volumes and checkpoints.
   Stop the previous deployment with its own stop script.
2. In a clean v0.2.6 checkout, run `./scripts/release/checkout-components.sh`.
   Rebuild the [pinned components](https://github.com/open-rec/openrec/blob/v0.2.6/release/COMPONENTS.md).
   Keep the management token private and consistent. In Cluster set the
   application database credentials before first startup.
3. On a fresh metadata store, the console imports legacy JSON once. Mount the
   authoritative data directory for this step. An empty server database starts
   with packaged graphs. Restore and verify previous publications and live plans
   before enabling traffic. Check item and user readiness, model revisions and
   experiment delivery on each instance.

For rollback, stop writers, preserve pending outboxes and restore the earlier
checkout with its matching volumes, configuration and model artifacts. Recheck
routing and readiness before reopening traffic. The old console cannot read the
new SQL state directly.

The source and optional [CPU model bundle](https://github.com/open-rec/openrec/tree/v0.2.6/model)
each have a SHA-256 checksum. See [validation](https://github.com/open-rec/openrec/blob/v0.2.6/release/VALIDATION.md)
for the fault tests and the scope of the measurements.
