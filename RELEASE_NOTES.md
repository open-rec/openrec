# OpenRec v0.2.5

## Run an online experiment

In **在线AB实验**, choose a scene and audience, set the traffic split, and
bind each group to a published Runtime graph. Eligible **猜你喜欢** requests
carry the actual group, revision and graph version. The Web Demo lists live
experiments by their eight-character hexadecimal IDs. Previewing a group
does not record production exposures or change the user's assignment.

## Measure feedback

Send explicit exposures and clicks with the original request, trace, item,
scene and position. The console compares first-list user conversion and
card CTR by revision, retains earlier calculations and shows reasons that
block promotion. Standalone provides a bounded diagnostic report in memory.
Cluster joins both history streams in Spark. Only completed Cluster comparisons
can qualify for manual promotion. Follow the [A/A walkthrough](https://github.com/open-rec/openrec/blob/v0.2.5/docs/online-experiments.md)
before directing traffic to a new graph.

Entity diagnostics now offer separate user, item and event searches. The
console also adds recall, ranking and analysis details. Grafana distinguishes
loaded models from service health and displays errors and JVM usage as ratios.

When a Spark report holds the execution slot, the training DAG waits up to
two minutes for rejected submissions. It only retries an explicit busy response
issued before execution. Standalone now excludes Kafka and HBase scrape targets.

## Upgrade and rollback

1. Back up console state, graph history, deployment overrides, streaming
   checkpoints and existing data. Stop the active deployment with its own
   stop script. Keep a copy of the previous checkout.
2. In a clean v0.2.5 checkout run `./scripts/release/checkout-components.sh`.
   Deploy the [seven pinned components](https://github.com/open-rec/openrec/blob/v0.2.5/release/COMPONENTS.md)
   together. Feature catalog 19 and bootstrap build 21 are unchanged.
3. Keep management endpoints private and set the same private
   `SERVING_GRAPH_TOKEN` for the server, console and Web Demo. Use a single
   console writer with persistent storage and one serving instance. After
   a server restart, explicitly restore and verify live plans.
4. In Cluster, apply the updated topic configuration and streaming jobs.
   Confirm that both `event` and `experiment` history advance before using
   reports. Standalone runs without Kafka. Existing clients can keep requesting
   recommendations. Upgrade feedback clients before measuring attribution.

To roll back, stop enrollment and remove any promoted routes, save reports
and stop the deployment. Restore the matching older checkout, console state,
configuration and compatible checkpoints. Verify readiness and routing
before resuming traffic. Retain experiment history separately.

The source archive and optional [CPU model bundle](https://github.com/open-rec/openrec/tree/v0.2.5/model)
each include a SHA-256 checksum. See [validation](https://github.com/open-rec/openrec/blob/v0.2.5/release/VALIDATION.md)
for the scope of functional checks. Earlier benchmarks retain their original versions.
