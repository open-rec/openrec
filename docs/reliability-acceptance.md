# Application availability acceptance for v0.2.6-dev

Local run on 2026-12-29 using isolated Docker projects and the bundled fixture.
See the [topologies](architecture.md#application-topology), [recovery procedures](reliability.md)
and [version comparison](../benchmark/results/v0.2.6-dev/README.md).

## State and failure checks

| Exercise | Observed behavior |
|---|---|
| Recreate Standalone server and console containers | Separate SQLite volumes restored revision 2 and the active experiment. The same user retained the same arm. Item and user requests passed after readiness returned. |
| Two concurrent runtime publishers | Eight rounds against distinct servers. Each produced one HTTP 200, one 409 and one new revision. Both replicas converged in every round. |
| Two concurrent console writers | Retrying the same create operation returned one experiment ID. Two different start keys with the same version produced one transition and one conflict. |
| Application PostgreSQL stopped | Warm instances served ranked responses using their verified snapshots. A new publication failed. Both replicas synchronized after connectivity returned. |
| Kill a server, ranker or console | The surviving application handled its respective checks after gateway detection. The restarted server restored the latest revision and both DAGs. The rank follower adopted the published model revision. The surviving console read the shared history. |
| Monitoring | Prometheus reported both servers and both rankers up. All nine application rules evaluated successfully. |

A further kill of the second recommendation process changed the console API's
matched count from 2/2 to 1/2 with one unavailable peer. The gateway returned
ranked item and user responses after 2.30 seconds of polling. After restarting
the process, the plan count returned to 2/2 before recommendation readiness
completed. Check both signals separately.

The short fault suite polls until a check passes. It permits failures during detection
and cannot establish zero downtime. Run the [isolated suite](../autotest/README.md#reliability)
for the process failures. The full deployment exercises below used two replicas each of
rec-server, rank-engine and rec-console, HAProxy, an application PostgreSQL database,
three Kafka brokers, Spark streaming, HDFS, Hive, Airflow and the algorithm runner.
The host, database and proxy were single instances. Their own failover is outside this study.

## Delivery and attribution

On a disposable Cluster, start an A/A plan restricted to a unique test cohort.
Wait for both servers to apply the generation. Stop broker delivery, request one list
for each of 24 distinct users from one server, and check the server's outbox.
The observed 48 pending facts comprised one decision and one outcome per request.
After killing and restarting the JVM with Kafka still down, all 48 remained pending.
The pending count drained to zero 11.09 seconds after starting the brokers in this run.

Send one exposure and the same click twice for the first card of each list.
Submit an extra click with an unrelated request ID and a genuine trace. Spark
counted 15 users in A and 9 in B, 24 unique clicked cards and one invalid event.
There were no missing decisions, lost facts, errors, timeouts or degraded outcomes.
Promotion remained blocked. The sample tests attribution integrity only.

A separate run exposed a race when sampling started immediately after publication.
A console can see the new generation while a peer still serves the previous plan.
The console now reports the applied replica count separately from registry consistency.
The full attribution check waits for all configured replicas. It passed three consecutive
runs after the change. This leaves the normal replication interval intact.

## Concurrent requests and daily recall

Both completed windows used eight readers through HAProxy, seven requesting items
and one requesting users. A separate writer sent one click approximately every second.
The first window overlapped scheduled daily recall. A manual publication was also
verified and repeated during the second complete window. All daily runs finished
successfully, including the final alias and online recall checks.

| Window | Item requests | Item P99 ms | User requests | User P99 ms | Accepted clicks | Distinct IDs in history |
|---|---:|---:|---:|---:|---:|---:|
| 300.51 s | 69,518 | 60.88 | 17,245 | 30.03 | 299 | 299 |
| 301.14 s | 239,952 | 16.66 | 19,358 | 20.47 | 300 | 300 |

Each of the 346,073 responses contained ten different IDs and finite rank scores.
No client observed a timeout or degradation flag. Every accepted click ID occurred
once in the event partition. A separate interrupted generator invocation was excluded.
The first window started with the bootstrap indexes. Later windows used indexes
recomputed from the live history. Candidate supply changed, so these windows cannot
be used to measure a throughput improvement. These are short stability checks.

## Repeat on a disposable deployment

Use a matching checkout and follow the [application setup](reliability.md).
Run the load command in one terminal and trigger daily recall in another while
it is running. The write option inserts real events into the selected environment.

```bash
python3 -m benchmark.cluster.soak --server http://127.0.0.1:13579 --clients 8 --seconds 300 --write
```

```bash
./deploy/cluster/verify/daily_recall.sh
```

Use the printed prefix to match every event ID from `<prefix>-click-0` through the
last accepted sequence number in `/openrec/hive/event/dt=YYYY-MM-DD/` in HDFS.
Include both UTC dates if necessary. The generator checks the API response and
returns a failure for invalid, partial or flagged lists and rejected writes. Check
the history separately after the stream catches up. Run the
[attribution test](../autotest/README.md#cluster-attribution) against a clean catalog.
