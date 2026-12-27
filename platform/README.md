# OpenRec platform configuration

The independent `bigdata-platform` checkout provides storage, scheduling, monitoring and
its own lifecycle commands. Both distribution startup scripts invoke this wrapper to add
the application settings. Run these examples from the distribution root.

```bash
./platform/platform.sh standalone config --quiet
./platform/platform.sh cluster config --quiet
./platform/platform.sh standalone up
./platform/platform.sh standalone smoke
./platform/platform.sh standalone down
```

The first argument chooses the configuration. The command and any explicit component
arguments go to the platform CLI. For example, `./platform/platform.sh cluster up kafka`
starts Kafka and its dependencies. Use the same mode for start, smoke, diagnostics and
shutdown. Treat resolved Compose output as sensitive.

| Setting | Standalone | Cluster |
|---|---|---|
| CPU affinity | Elasticsearch shares `OPENREC_STANDALONE_CPUSET` with rec-server when set | Unchanged |
| Grafana | OpenRec dashboard, console embedding and anonymous Viewer access on the development network | Same dashboard and permissions |
| Prometheus | rec-server plus infrastructure | Adds rank-engine |
| Kafka | Inactive | The initializer creates item, user and event topics. Cluster smoke checks replication factor 3 for all three. |
| Airflow | Inactive | Mounts the distribution DAGs and read-only DAG configuration. Only the LocalExecutor scheduler receives `SERVING_GRAPH_TOKEN`. |

Set the same `SERVING_GRAPH_TOKEN` for the complete cluster startup to override the example
value. Add extra topics through `KAFKA_TOPICS` by including all three OpenRec topics in the
comma-separated list. The wrapper scopes `COMPOSE_FILE` and the DAG path to the infrastructure
process. The application containers are assembled separately.

Direct calls to `bigdata-platform/platform.sh` select its generic defaults. Switching mode
or configuration can recreate containers. The shared Docker network and existing named
volume identities stay the same. Use separate environments for simultaneous deployments.

The [Standalone startup script](../standalone/README.md#cpu-placement-on-large-linux-hosts)
chooses CPUs on large NUMA hosts. The platform wrapper alone only applies an
explicitly provided CPU list. An empty value leaves placement to Docker.

## Cluster ingestion

The default platform creates 12 partitions per topic with three replicas. The server
keys items by item ID, users by user ID and events by source user ID. Topic auto-creation
is disabled. A version 1 update carries the mutation time in milliseconds.

```json
{"schemaVersion":1,"entityType":"item","operation":"UPDATE","occurredAt":1792022400000,"data":{"id":"item_1","scene":"scene_0","status":1}}
```

Consumers apply the operation, including user and item tombstones. Business timestamps
inside `data` keep their original units. The streaming adapters also accept legacy
bare entities as inserts. Public cluster event deletion remains unsupported.
