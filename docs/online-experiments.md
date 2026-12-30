# Online A/B experiments

Use the [matching component set](../release/openrec.json) for both deployment modes.
Keep service volumes persistent. [Replicated Cluster deployments](reliability.md)
share a PostgreSQL control plane. Keep management endpoints and the demo
inside a trusted environment. Supply a private `SERVING_GRAPH_TOKEN` to the three services.

## Run an A/A check

1. In **在线AB实验 → 实验管理**, choose **创建实验**. Enter a hypothesis, owner and a scene
   with candidates, such as `scene_0`. Select `default` for both groups. In a disposable
   deployment set enrollment to 100% so every eligible user receives a group.
2. Save the draft. New experiments receive an eight-character lowercase hexadecimal `ab_id`
   (e.g. `0a1b2c3d`). Treat it as a string, including leading zeros. Older `EX-` IDs remain
   valid. The ID stays fixed through renames, pauses and revisions. Start the
   experiment with a representative user. The server verifies each referenced graph, runs a
   warmup and checks it again with its ordinary time budgets. A failed update preserves the
   previous plan. An experiment can only use published, enabled Runtime versions.
3. In **路由与流量**, preview a user. This runs the live router without executing the graph.
   Open **猜你喜欢** in the [Web Demo](../web/) with the same identity and scene.
   On a phone open **设置**. The list header shows the experiment, revision, group and Runtime.
   Select **推荐解释** for the graph version and request IDs. Leave it in **跟随线上**
   to collect ordinary traffic. Select a specific experiment to inspect either group read-only.
4. Let a card remain at least half visible for one second, then click it. In **效果报表** choose
   **计算报表**. Cluster ingestion is asynchronous. Recompute after both history streams have
   committed their partitions. Older report batches remain selectable.
5. For an A/B test, create a second Runtime in **Runtime 方案**. For example, change the
   `operation` node's `diversifySlots` from 0 to 2, publish and enable it. Pause the A/A test and
   choose **新建修订**. Bind B to that Runtime and start the new revision. Expand the graph
   comparison to verify the intended differences. A/A is a routing check only.

## Routing and isolation

Only item recommendations with `params.placement = "guess"`, a matching scene and a nonempty
`userId` qualify. An optional string-valued request parameter can further restrict the audience.
Set trusted audience parameters in the application serving layer. Two active plans for the same
scene must specify distinct values of the same attribute. Explicit manual routes, debug requests,
historical replay, related items, user recommendations and direct Hot/New tables stay outside the
randomized population.

The assignment uses separate, deterministic enrollment and group buckets over the experiment
identity, target, scene, placement and user. Enrollment and B weight use basis points. The UI
shows percentages. A user outside enrollment follows the ordinary route. Revisions retain
bucket positions, so moving a threshold changes only the affected range. Revisions have separate
reports. The server captures the actual graph before request admission.

`GET /api/experiments` on the **Web Demo** returns `activeExperiments` with one entry per live
experiment. The legacy `experiments` array lists Runtime names. Selecting an ID sends its revision
and optional `group_id` to the demo backend. The authenticated backend bypasses enrollment and
audience filtering for this inspection, checks scene and placement, and runs the pinned graph.
There is no production exposure, feedback, feature update or experimental decision for this
request. A stale selection fails closed. **跟随线上** clears the selection. The management token
stays on the server.

## Measurement and release checks

Retain the recommendation's `context.traceId`, `context.requestId`, user, scene and original
one-based result position on each card. Send an independent `eventId` for each behavior and
reuse it on retries. Use event times in epoch seconds. An early click on a visible card generates
an explicit exposure. Attribution accepts exposure within five minutes of a returned item and
clicks or dislikes within 30 minutes of the first valid exposure. Identity, request, trace,
scene, position and item must match. Standalone synthetic exposure only feeds filtering.

The primary rate divides users clicking their **first assigned list** by all distinct assigned
users, including errors and empty lists. Card CTR divides clicked exposed cards by uniquely
exposed cards across all requests. The report shows B minus A in percentage points with a
Newcombe 95% interval, the sample ratio test, P99 and execution and attribution diagnostics.
Comparisons across revisions or experiments are descriptive. Keep model releases and recall
aliases stable during an experiment. The snapshot pins DAGs, and does not freeze mutable external
dependencies.

Standalone retains at most 10,000 rows for 24 hours in memory. Restarting loses this diagnostic
buffer. Cluster records decisions and terminal outcomes in the `experiment` Kafka topic with
trace keys. The existing `event` stream carries behaviors. Flink or Spark writes UTC partitions
under `/openrec/hive/experiment/dt=YYYY-MM-DD`. Spark resolves behavior mutations before joining.
In Cluster, each rec-server commits decision and outcome rows to a private SQLite outbox
before asynchronous delivery. It deletes a batch only after all Kafka acknowledgements.
A replay after a crash may repeat a message. The analysis job deduplicates by trace and kind.
Monitor `openrec_experiment_delivery_total`, `openrec_experiment_outbox_pending` and
`openrec_experiment_outbox_lost`. A full or unavailable disk can still lose a fact.
Check every replica before interpreting the report.

End enrollment explicitly. Only a completed Cluster comparison can qualify for manual promotion.
The report waits 35 minutes for feedback and one extra hour for late data. Checks include active
time excluding pauses, minimum group size, distinct graphs, a positive lower confidence bound
above the predeclared lift, sample ratio p ≥ 0.001, P99 and rate regression limits. Verify both
input watermarks before confirming. Promotion routes all eligible users in that scope to B.
**撤销推广** removes that scoped route and returns traffic to its ordinary routing policy.
There is no automatic winner selection.

## Wait for a published plan

In replicated Cluster mode the experiment page shows how many servers have applied
the published plan. Refresh after a change. Before collecting a comparison, verify
`GET /api/experiments` returns `synced=true` and the intended active ID. When
`replicaSync` is present, wait for `matched == total`. An unreachable replica
contributes to `unavailable` and cannot count as synchronized. The check reads
each configured instance outside the publication lock. It measures the current
plan generation, independently of recommendation readiness and fact delivery.

## Operational recovery

The console stores revision snapshots, audit entries, pending intents and batch reports in
SQLite for Standalone or PostgreSQL for Cluster. Rec-server restores its published plans and
routing on restart. Verify `/ready` and the [runtime revision](reliability.md#upgrade-and-verify)
on each replica. A fresh database during an upgrade may require restoring named graphs from
console history and selecting **恢复生效计划**. Activation checks the expected checksum and
generation. Investigate interrupted revisions and delivery loss before any promotion.
Backlog, reported losses or unreachable fact replicas block confirmation.

The console API uses `POST /api/experiments` for creation and
`POST /api/experiments/{ab_id}/actions` for state changes. Reuse the same `key` on retries.
Updates require the current `expectedRevision` and `expectedVersion`. The `preview` endpoint
reads the live router. Use `GET` or `POST` on `/api/experiments/{ab_id}/reports?revision=1` to read
or recompute a report. The OpenAPI schema documents request bodies.
