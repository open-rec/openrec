# Application availability and recovery

Standalone keeps the runtime and console metadata in separate SQLite files on their
respective service volumes. SQLite ships with the applications. Standalone has no
Kafka dependency. Cluster uses a shared PostgreSQL database for publications, console
history, experiment plans and pending operations. The application database has its
own volume and application role, independent of the Airflow and Hive databases.

See the [Standalone topology](../deploy/standalone/README.md), [Cluster data paths](../deploy/cluster/README.md)
and [two-replica routing diagram](../deploy/cluster/README.md#optional-application-replicas).

## Start two application replicas

From a matching source checkout, follow the [Cluster prerequisites](../deploy/cluster/README.md).
For a fresh deployment, supply secrets through the environment before first startup.
Set `APP_DB_ADMIN_PASSWORD`, `OPENREC_METADATA_USER`, `OPENREC_METADATA_PASSWORD`
and `SERVING_GRAPH_TOKEN`. Keep the same values on subsequent runs.

```bash
OPENREC_HA=true ./deploy/start.sh cluster
python3 deploy/cluster/ha/compose.py ps
./deploy/stop.sh cluster --keep-platform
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
| rank-engine | 8123 | Model revisions in PostgreSQL and immutable model artifacts under `/models` | Warmed inference executors and feature snapshots |
| rec-console | 8095 | Catalog, confirmed state, operations, experiment reports and advisory locks in PostgreSQL | Application process and caches |

Allow memory for both feature snapshots and both JVMs. This example runs on one Docker host.
HAProxy, the database, the host, model storage and infrastructure dependencies remain failure
domains. For multi-host deployment supply redundant ingress, a managed or replicated database,
model storage available at identical paths on every ranker, and persistent per-instance
outbox disks. Review capacity, backups, restore procedures and network isolation separately.
The optional topology covers the application layer only.

## Upgrade and verify

1. Back up the old console data directory, model volume and database, then stop old writers.
   Rebuild images before using `--reuse-images`. Older console and rank-engine images lack the PostgreSQL driver.
2. The console imports existing SQL documents or legacy JSON plus both daily DAG histories
   into structured tables on first connection. Mount the authoritative volume for this step.
   The original documents and files remain unchanged. Check `python -m rec_console.manage pending`
   in the new console environment. See the [console migration and recovery guide](https://github.com/open-rec/rec-console/blob/master/docs/deployment.md#metadata-storage).
   An empty rec-server runtime database starts from classpath
   graphs. Restore previous publications and revalidate live plans from the console before opening
   traffic on a first upgrade from an in-memory server. Check both item and user routes.
3. Check each instance directly on the service network. With the `X-OpenRec-Token` header,
   `GET /internal/serving-graph/sync` should show matching positive `current` and `desired`
   revisions and a recent `lastSync` in epoch seconds. Compare `model_revisions` and
   `model_runtime.current` with `model_runtime.desired` on each rank-engine health response.
   Check both targets and confirm `unavailable_targets` is empty.
4. Stop writers before restoring a backup. Restore compatible model artifacts, active records
   and metadata together. Restart the application replicas and verify the desired revisions.
   Restore individual configurations by publishing a new revision through the console.
   Never clear a volume just to reset a failed health check.

## Runtime storage and startup

For an external PostgreSQL service set `OPENREC_METADATA_URL` for the console and
`OPENREC_RUNTIME_JDBC` for the JVM, plus the application credentials above. Cluster
defaults `RANK_RUNTIME_URL` to the console URL. The application role needs schema
usage and table creation. Serving graphs and ranking models have independent revisions.
The model table stores paths, load parameters and checksums. Provision identical model
and feature files at those paths before scaling out. The default rank namespace follows
the bootstrap manifest. Use an explicit `RANK_RUNTIME_NAMESPACE` only when all replicas
should share that namespace across restarts and bundle changes.

| Situation | Serving behavior |
|---|---|
| Empty store | rec-server initializes the local graphs. Rankers use configured defaults or import a verified legacy release for the same bundle. |
| Storage unreachable on cold start | Log the outage and warm local defaults. Check `usingDefaults` on the graph sync endpoint and `model_runtime.source` on each ranker. |
| Storage unavailable after synchronization | Serve the last verified configuration. Managed publications fail. |
| Known revision fails validation | Keep the prior runtime in memory and withhold readiness until the published configuration can be verified. |

Replicas poll every two seconds and prepare changes locally. A cold replica may serve
different recommendations from a warm peer until recovery. Check revisions before
adding capacity when strict version parity is required. Read back the active version
after a rejected publication or lost response. The console keeps an unconfirmed
commit pending and compares the serving revision and both artifact digests
before recording success. Item and user synchronization run independently.

For a single instance, set `OPENREC_RUNTIME_JDBC=''` to use in-memory graphs and
`RANK_RUNTIME_URL=''` to use local model records. Stop old writers before changing
backends. In the default namespace a confirmed publication archives an existing
local record as `<target>.migrated.json`. Keep these archives with the volume
and republish the intended releases when returning to file mode. An explicit
namespace skips migration. The HA template requires PostgreSQL for the
server and console.

## Recover one replica

1. Check the gateway and each replica from the service network. Compare the affected
   instance with its peer before restarting anything. Confirm spare capacity with one
   replica and keep the healthy instance running.
2. For a failing server, preserve its outbox volume. Check `/health`, `/ready/runtime`
   and `/ready` separately. During a PostgreSQL outage, leave working processes up,
   pause publishers and restore connectivity first. For a 409, read back the version
   and review the accepted change before submitting an update.
3. After fixing the cause, restart only the affected service. For example, from the
   distribution root run `python3 deploy/cluster/ha/compose.py restart rec-server-peer`.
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

Prometheus loads the [application alert rules](../deploy/platform/monitoring/reliability.rules.yml).
HA mode scrapes both instances separately. Inspect the Alerts page and configure notification
delivery for your environment. The sample thresholds are starting points.

* `OpenRecRankRuntimeUnavailable` warns after one minute of failed model runtime reads.
  A ready ranker may still be serving a default or a previous publication.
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
