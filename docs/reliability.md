# Application availability and recovery

Standalone keeps the runtime and console metadata in separate SQLite files on their
respective service volumes. SQLite ships with the applications. Standalone has no
Kafka dependency. Cluster uses a shared PostgreSQL database for publications, console
history, experiment plans and pending operations. The application database has its
own volume and application role, independent of the Airflow and Hive databases.

See the [Standalone topology](../standalone/README.md), [Cluster data paths](../cluster/README.md)
and [two-replica routing diagram](../cluster/README.md#optional-application-replicas).

## Start two application replicas

From a matching source checkout, follow the [Cluster prerequisites](../cluster/README.md).
For a fresh deployment, supply secrets through the environment before first startup.
Set `APP_DB_ADMIN_PASSWORD`, `OPENREC_METADATA_USER`, `OPENREC_METADATA_PASSWORD`
and `SERVING_GRAPH_TOKEN`. Keep the same values on subsequent runs.

```bash
OPENREC_HA=true ./cluster/start.sh
python3 cluster/ha/compose.py ps
./cluster/stop.sh --keep-platform
```

The default Cluster example still starts one instance of each application. With HA enabled,
HAProxy owns the usual ports. It checks each recommendation instance at `/ready`,
uses `/ready/runtime` for management and `/health` for ranking, and sends console requests
to replicas that pass `/ready`. Model management stays accessible while inference is
unready. The proxy never retries a mutation. Expect some failed requests during failure
detection. Check the response before retrying operations with the same idempotency key.

| Service | Port | Shared state | Local state |
|---|---:|---|---|
| rec-server | 13579 | Immutable runtime revisions in PostgreSQL | Compiled plans and one durable outbox per replica |
| rank-engine | 8123 | Model artifacts and active records under `/models` | Warmed inference executors and feature snapshots |
| rec-console | 8095 | Metadata and publication locks in PostgreSQL | Application process and caches |

Allow memory for both feature snapshots and both JVMs. This example runs on one Docker host.
HAProxy, the database, the host, model storage and infrastructure dependencies remain failure
domains. For multi-host deployment supply redundant ingress, a managed or replicated database,
shared model storage with advisory file locking and atomic rename, and persistent per-instance
outbox disks. Review capacity, backups, restore procedures and network isolation separately.
The optional topology covers the application layer only.

## Upgrade and verify

1. Back up the old console data directory, model volume and database, then stop old writers.
   Rebuild images before using `--reuse-images`. Older console images lack the PostgreSQL driver.
2. The console imports legacy JSON in `serving_graph`, `experiments` and `models` once on a
   fresh metadata store. Use the volume containing the authoritative history for that first start.
   The import leaves the input files unchanged. An empty runtime database starts from classpath
   graphs. Restore previous publications and revalidate live plans from the console before opening
   traffic on a first upgrade from an in-memory server. Check both item and user routes.
3. Check each instance directly on the service network. With the `X-OpenRec-Token` header,
   `GET /internal/serving-graph/sync` should show matching positive `current` and `desired`
   revisions and a recent `lastSync` in epoch seconds. Compare `model_revisions` on each
   rank-engine health response. A replica only announces readiness after local verification.
4. Stop writers before restoring a backup. Restore compatible model artifacts, active records
   and metadata together. Restart the application replicas and verify the desired revisions.
   Restore individual configurations by publishing a new revision through the console.
   Never clear a volume just to reset a failed health check.

For an external PostgreSQL service set `OPENREC_METADATA_URL` for the console and
`OPENREC_RUNTIME_JDBC` for the JVM, pointing at the same database, plus the application
credentials above. The bundled database remains part of the standard Cluster profile.
The application role needs schema usage and table creation. The database is absent from
request-time routing. During a database outage the last verified local runtime keeps serving,
new publications fail, and cold replicas wait for a verified snapshot. Publication uses
compare-and-set and replicas poll every two seconds. Several revisions can briefly coexist.
A rejection or lost response calls for reading back the active state before retrying.

## Recover one replica

1. Check the gateway and each replica from the service network. Compare the affected
   instance with its peer before restarting anything. Confirm spare capacity with one
   replica and keep the healthy instance running.
2. For a failing server, preserve its outbox volume. Check `/health`, `/ready/runtime`
   and `/ready` separately. During a PostgreSQL outage, leave working processes up,
   pause publishers and restore connectivity first. For a 409, read back the version
   and review the accepted change before submitting an update.
3. After fixing the cause, restart only the affected service. For example, from the
   distribution root run `python3 cluster/ha/compose.py restart rec-server-peer`.
   Confirm the revisions match and exercise both recommendation routes. Allow the
   gateway to observe two passing checks before working on the next replica.
4. Query `/internal/serving-graph/facts` with the management token on **each** server.
   A healthy peer cannot replay another instance's disk. Wait for `pending` to drain,
   investigate any increase in `lost`, and reconcile Spark reports with the event
   partitions before using them for decisions. Kafka acknowledgments alone only
   establish delivery to the broker.
5. For a ranker, compare `model_revisions` and release digests, verify shared paths
   are mounted identically and restore a known good release via the console. Check
   inference on both targets before returning the peer to service.

Standalone has no failover peer. Stop the writers before copying the two SQLite
volumes, including any journal files. Restore a consistent pair with the same
configuration, then check the console history, runtime revision and both routes.
Keep a maintenance window for the restart.

## Observe and respond

Prometheus loads the [application alert rules](../platform/monitoring/reliability.rules.yml).
HA mode scrapes both instances separately. Inspect the Alerts page and configure notification
delivery for your environment. The sample thresholds are starting points.

* For revision drift or pending models, compare both instances, check PostgreSQL connectivity
  and verify the artifact paths and digests. An invalid model or runtime must be fixed or
  rolled back before a restarted replica can receive traffic.
* For failed warmup, inspect the actual node and rank results, fix the dependencies or sample
  and follow the [readiness procedure](recommendation-readiness.md).
* For experiment backlog, preserve each replica's volume and repair Kafka delivery. Check the
  [experiment recovery procedure](online-experiments.md#operational-recovery) before promotion.
* For saturation use per-target concurrency limits and circuit settings after measuring the
  deployment. `OPENREC_ITEM_CONCURRENCY`, `OPENREC_USER_CONCURRENCY` and
  `OPENREC_FAILURE_THRESHOLD` each default to zero, which disables that limit.
  The capacity check rejects a whole request with HTTP 429. Consecutive failed executions
  open the target circuit, which returns HTTP 503 and admits one trial after
  `OPENREC_COOLDOWN_MS` (default 5000). These checks do not switch recall or ranking policies.

See [local acceptance results](reliability-acceptance.md) for measured behavior during failures.
Run the [isolated reliability suite](../autotest/README.md#reliability) to exercise recovery
without stopping a running example.
