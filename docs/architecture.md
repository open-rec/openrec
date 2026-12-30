# OpenRec distribution architecture

## Repository boundaries

OpenRec uses a multi-repository architecture. Components own their runtime and API contracts.
The distribution pins compatible versions and assembles them into
[standalone and cluster deployments](https://github.com/open-rec/.github/blob/master/profile/architecture.md).

```mermaid
flowchart TD
    Distribution[openrec] --> Platform[bigdata-platform]
    Distribution --> Server[rec-server]
    Distribution --> Console[rec-console]
    Distribution --> Algorithm[rec-algorithm]
    Distribution --> Processor[data-processor]
    Distribution --> Rank[rank-engine]
    Distribution --> SDK[sdk]
    SDK --> Server
    Console --> Server
    Console --> Algorithm
    Console --> Rank
    Server --> Rank
    Processor --> Platform
    Algorithm --> Platform
```

| Owner | Stable responsibility | Key contracts |
|---|---|---|
| `openrec` | Distribution manifest, deployment composition, sample experience, cross-repo acceptance | Component refs, ports, health and release gates |
| `rec-server` | Online recommendation and ingestion API | HTTP protocol, serving graph, recall store |
| `rec-console` | Operator control plane | Recall/model/graph release APIs, Airflow integration |
| `rec-algorithm` | Offline computation and artifact publication | Recall rows, features, model metadata |
| `rank-engine` | Model loading and online inference | Model artifact and inference API |
| `data-processor` | Streaming mutation projections | Kafka envelope, Elasticsearch/Redis/HBase/Hive schemas |
| `bigdata-platform` | Dependency lifecycle and observability | Service names, ports, volumes, health checks |
| `sdk` | Application integration | Recommendation and push client contract |

## Application topology

| Deployment | Traffic entry | Runtime and control state | Recovery |
|---|---|---|---|
| [Standalone](../deploy/standalone/README.md) | Direct service ports | Independent SQLite volumes for server and console | Restart and verify each DAG, in-memory observations reset |
| [Cluster](../deploy/cluster/README.md) | Direct service ports | Application PostgreSQL, model releases on shared storage, local SQLite outbox | Restore the verified revision and replay pending facts |
| [Cluster with replicas](../deploy/cluster/README.md#optional-application-replicas) | HAProxy on the same three ports | Same contracts with a private outbox per server | Route to healthy peers while a replica restarts and synchronizes |

The [recovery guide](reliability.md) covers deployment, admission checks and failure handling.
The console records catalog versions, pending operations, confirmed publications
and experiment reports in its own tables. It compares those records with the
serving state reported by rec-server, rank-engine and Elasticsearch. Serving
requests do not query the console tables.

The two-replica example applies to the three application services. Infrastructure replication
and failover remain the responsibility of the deployment.

## Online experiments

The console publishes an audience, traffic split and two pinned graphs. rec-server
returns the assignment with each eligible list. Clients retain its request and trace
IDs and send explicit exposure and feedback events. Manual previews stay outside
the comparison. Standalone uses a bounded in-memory report. Cluster joins the
experiment and event streams in Spark. See [online experiments](online-experiments.md)
for attribution windows, recovery and promotion checks.

## Standalone data path

1. The loader imports users, items, and events to Redis.
2. Recall tables are loaded into versioned Elasticsearch indexes behind stable active aliases.
   User, item and event pushes write to Redis. Hot and New read only the published
   Elasticsearch aliases. The local loader controls when snapshots change.
3. rec-server warms a representative graph with an independent budget and verifies consecutive
   normal-budget successes before `/ready` admits recommendation requests.
4. The Web Demo or SDK calls `rec-server`; the DAG recalls, filters and combines candidates,
   bypasses remote ranking by default, and returns results.
5. Startup validates pre-selection recall diagnostics and the final result before starting Web Demo.
   The standalone console manages the serving graph and exposes diagnostics and monitoring.

Standalone is the minimum release acceptance because it verifies the shared online contracts with
far fewer moving parts.

The server persists the graph, routes and experiment bindings in one runtime snapshot.
The console keeps a separate publication history and serializes local edits. Preserve
both volumes during an upgrade. Single-process recovery includes a service interruption.

## Cluster data and control paths

```mermaid
sequenceDiagram
    participant C as Client
    participant O as rec-server
    participant K as Kafka
    participant P as data-processor
    participant D as Redis/HBase/Hive
    participant A as Airflow/rec-algorithm
    participant M as rec-console
    participant DB as PostgreSQL
    participant E as Elasticsearch/models
    participant R as rank-engine

    C->>O: push user/item/event mutation
    O->>K: versioned mutation envelope
    K->>P: ordered partition stream
    P->>D: online projection and historical retention
    P->>E: latest New mutation per item including deletes
    A->>D: read cumulative training data
    A->>E: publish staged recall/model artifact
    M->>E: validate and activate recall aliases
    M->>R: request model activation
    R->>DB: commit verified model paths and digests per target
    R->>DB: poll for the latest item and user revisions
    R->>E: verify model and feature files before local activation
    M->>O: Publish with expected generation
    O->>DB: Commit one immutable runtime revision
    O->>DB: Replicas poll for desired revision
    O->>O: Verify and prepare local execution
    C->>O: recommend
    O->>D: online entities and filters
    O->>E: active recall aliases plus live changes for New
    O->>R: rank candidates with active model
    O-->>C: ranked response
    opt Eligible experiment
        O->>K: Replay decision and outcome from local outbox
        C->>O: Feedback with request and trace IDs
        O->>K: Exposure and click events
        K->>P: Experiment and event streams
        P->>D: Persist history for Spark attribution
    end
```

Hot and New share the scheduled Spark publication path. The New stream writer lives
in data-processor. It stores one mutable document per item in a separate Elasticsearch
index so immutable releases remain safe to validate, switch and roll back. The serving
reader applies moves, deletions and changes to visibility across releases. The console
previews this same reader without running ranking or recording exposure.

The control plane does not execute recommendation traffic. It validates and changes versioned
configuration or artifact pointers; online instances continue reading stable contracts.

## Feature and model lifecycle

The control plane separates the global feature catalog, offline training, and online deployment.
Catalog registration describes capability, not observed data availability. The algorithm runner's
`training_models` metadata determines which features the cluster training pipeline can materialize;
encoder support alone does not make a feature trainable in that pipeline.

Training follows `rec-console → Airflow → rec-algorithm Spark preparation → offline trainer`.
Rank-engine loads and scores artifacts; it does not execute training. Training remains available
when inference is stopped. Feature engineering, new data collection, and model adapters remain
engineering tasks.

Each model release binds its ordered source/candidate feature selection, selected-definition
fingerprints, fitted encoders, training configuration, evaluation results, and weights. Training
creates a retained immutable version without changing the active model. Publication is explicit
and cannot override the trained selection. Rollback restores the original weights and encoders
without refitting. The `global` artifact scope does not restrict recommendations to a scene named
`global`; item and user ranking have separate deployment targets.

New-format selected-definition fingerprints tolerate unrelated catalog additions while rejecting
incompatible dependencies. Legacy artifacts retain their exact-catalog compatibility checks.
Activation and feature refresh must preserve a consistent model/encoding snapshot. Missing-column
checks do not establish per-entity completeness or freshness; individual missing values follow
the fitted encoder's policy.

Model management is enabled in cluster mode. Standalone retains monitoring, entity diagnostics,
and serving-graph operations. Deploy companion components from `release/openrec.json` together,
and retain a compatible model when rolling software back.

## Publication and admission

A publication compares the expected generation with the shared revision. Concurrent
stale writes return HTTP 409. A read from a different replica may observe the preceding
revision until synchronization finishes. The server executes its local graph without
a database query per request. Rankers use PostgreSQL to synchronize model revisions,
load artifacts at identical paths and expose their active revisions in `/health`.
See [runtime storage and startup](reliability.md#runtime-storage-and-startup) for
the optional local mode and behavior during a database outage.

In replicated mode Airflow and the algorithm runner contact application services through
the gateway. Model management and runtime publication have separate health checks
from inference and recommendation. This lets operators repair a configuration even
while the serving checks reject requests. The console reads experiment delivery
counters directly from each server to detect missing observations.

## Failure boundaries

- If rank inference fails or is disabled, serving policy determines whether to bypass ranking or
  fail the request.
- A recall staging-index failure cannot replace an active alias; activation occurs only after count
  and mapping validation.
- Kafka processing is decoupled from the request response, so cluster pushes acknowledge ingestion
  before all projections become visible.
- Historical Hive/HDFS data is append-oriented; entity deletes are represented as tombstones while
  serving projections are removed.
- Release rollback switches a retained immutable artifact rather than rebuilding it.

## Distribution compatibility

`release/openrec.json` is the machine-readable root of the dependency graph. Development manifests
may point to branches. A stable release must pin component tags or full commit SHAs and must never
depend on floating container tags. See [versioning](versioning.md).

## Runtime baseline and readiness

All OpenRec Java source artifacts require Java 21, including graph/proto/contrib, SDK and init.
rec-server and Web Demo use Spring Boot 4.1.1; data-processor and the algorithm runner align with
Spark 4.0.4/Scala 2.13 and Flink 2.2.1. rec-console and rank-engine remain Python services. Platform
storage daemon JVMs are independent of this application baseline.

rec-server `/health` is liveness, `/ready` is recommendation admission, and publishing a graph
invalidates readiness until its configured samples verify the new plan. Debug
`recallDiagnostics` measures each recall node's supply before merging and final selection;
`recallScores` describes channel contributions only for returned items. Startup smoke validates
the former without imposing a final channel distribution. The [readiness guide](recommendation-readiness.md)
and [CI guide](ci.md) define the current acceptance sequence.
