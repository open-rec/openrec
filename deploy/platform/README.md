# OpenRec platform configuration

The independent `bigdata-platform` checkout provides storage, scheduling, monitoring and
its own lifecycle commands. Both distribution startup scripts invoke this wrapper to add
the application settings. Run these examples from the distribution root.

```bash
./deploy/platform/platform.sh standalone config --quiet
./deploy/platform/platform.sh cluster config --quiet
./deploy/platform/platform.sh standalone up
./deploy/platform/platform.sh standalone smoke
./deploy/platform/platform.sh standalone down
```

The first argument chooses the configuration. The command and any explicit component
arguments go to the platform CLI. For example, `./deploy/platform/platform.sh cluster up kafka`
starts Kafka and its dependencies. Use the same mode for start, smoke, diagnostics and
shutdown. Treat resolved Compose output as sensitive.

| Setting | Standalone | Cluster |
|---|---|---|
| CPU affinity | Elasticsearch shares `OPENREC_STANDALONE_CPUSET` with rec-server when set | Unchanged |
| Elasticsearch cluster name | `ES_CLUSTER_NAME` defaults to `openrec-es` | Same |
| Grafana | OpenRec dashboard, console embedding and anonymous Viewer access on the development network | Same dashboard and permissions |
| Prometheus | rec-server plus infrastructure | Adds rank-engine |
| Kafka | Inactive | The initializer creates item, user, event and experiment topics. Cluster smoke checks replication factor 3 for all four. |
| Airflow | Inactive | Mounts the distribution DAGs and read-only DAG configuration. Only the LocalExecutor scheduler receives `SERVING_GRAPH_TOKEN`. |

Set the same `SERVING_GRAPH_TOKEN` for the complete cluster startup to override the example
value. Add extra topics through `KAFKA_TOPICS` by including all four OpenRec topics in the
comma-separated list. The wrapper scopes `COMPOSE_FILE` and the DAG path to the infrastructure
process. The application containers are assembled separately.

Direct calls to `bigdata-platform/platform.sh` select its generic defaults. Switching mode
or configuration can recreate containers. The shared Docker network and existing named
volume identities stay the same. Use separate environments for simultaneous deployments.

## Elasticsearch identity

The generic platform defaults to `elasticsearch`. Both OpenRec launchers set
`openrec-es` unless the calling shell supplies a name. For example, run
`ES_CLUSTER_NAME=qa-search ./deploy/start.sh standalone` or export the variable before
`./deploy/start.sh cluster`. Keep the same setting on subsequent starts. Changing it
recreates the ES container and keeps its volumes. The clients and exporter
continue to use `https://elasticsearch:9200` inside the network. The Grafana
dashboard reads the cluster label from the exporter.

The [Standalone startup script](../standalone/README.md#cpu-placement-on-large-linux-hosts)
chooses CPUs on large NUMA hosts. The platform wrapper alone only applies an
explicitly provided CPU list. An empty value leaves placement to Docker.

## Reading the online dashboard

The embedded dashboard refreshes every 10 seconds over HTTP. The rec-console
proxy supports HTTP requests only, so both OpenRec modes disable Grafana Live
by default. If you use a WebSocket-capable proxy or access Grafana directly,
set `GF_LIVE_MAX_CONNECTIONS` to a positive limit before startup to enable Live.
The generic platform keeps Grafana's own default.

The Grafana dashboard reports Prometheus scrape status for configured jobs.
Standalone tracks rec-server, Redis and Elasticsearch. Cluster adds Kafka, HBase
and rank-engine. After switching modes with retained volumes, old series can
remain visible during the Prometheus lookback window.
A component with both reachable and unreachable targets shows partial failure.
The HBase panel separately reports endpoint probes. Cluster shows ranking model
load state for item and user targets independently. Missing series are left empty.

API Error Ratio groups failures by Runtime and divides by completed API calls
in the same interval, using the API timer count. A window with completions and
no errors shows 0%. A window with no completions has no ratio. The display is
bounded to 0–100%. Elasticsearch shows node heap usage relative to the JVM heap
limit and the share of active shards among active, initializing and unassigned
shards. A single-node deployment may have all primaries available while replicas
are unassigned.

## Cluster ingestion

The default platform creates 12 partitions per topic with three replicas. The server
keys items by item ID, users by user ID, events by source user ID and experiment facts by
recommendation trace ID. Experiment records have their own history-only stream. Topic auto-creation
is disabled. A version 1 update carries the mutation time in milliseconds.

```json
{"schemaVersion":1,"entityType":"item","operation":"UPDATE","occurredAt":1792022400000,"data":{"id":"item_1","scene":"scene_0","status":1}}
```

Consumers apply the operation, including user and item tombstones. Business timestamps
inside `data` keep their original units. The streaming adapters also accept legacy
bare entities as inserts. Public cluster event deletion remains unsupported.
