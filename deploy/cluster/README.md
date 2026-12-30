# OpenRec Cluster Example

This example demonstrates distributed integration and application recovery. The default topology exposes development credentials and includes single points of
failure; isolate it from untrusted networks and review the security, persistence, backup, and
capacity requirements of every dependency before using real data.

The default Cluster starts one instance of each application. A dedicated PostgreSQL
database stores runtime revisions, publication history and experiment definitions.
The serving path reads a verified local snapshot. Database polling and publication
run outside the recommendation request. Each server persists pending experiment
facts on its own volume before delivery to Kafka.

This example is the composition root for the complete distributed OpenRec recommendation chain.
It combines infrastructure from `bigdata-platform`, service-owned containers from `rec-server`,
`rank-engine`, `rec-algorithm`, and `rec-console`, the Spark `data-processor`, OpenRec Airflow DAGs,
sample data, and the Web Demo.

```mermaid
flowchart TB
    Client["Web Demo · SDK"] -->|recommend · push| API["rec-server · 13579<br/>Local serving DAGs"]
    Console["rec-console · 8095<br/>Releases and experiments"] -->|publish| API
    Console --- PG[("PostgreSQL<br/>Control metadata and runtime revisions")]
    API -. synchronize .-> PG
    API -->|score| Rank["rank-engine · 8123"]
    Rank -. model revisions .-> PG
    Rank --> Models[("Model artifacts<br/>and feature files")]
    Console -->|activate| Rank
    API -->|retrieve| ES[("Elasticsearch<br/>Aliases and live New index")]
    API -->|entities · filters| Redis[(Redis)]
    Rank -->|features| Redis
    API -->|mutations| Kafka[(Kafka)]
    API --> Outbox[("Local SQLite<br/>Experiment outbox")]
    Outbox -->|decisions · outcomes| Kafka
    Kafka --> Stream["data-processor<br/>Spark streaming or Flink"]
    Stream -->|features| Redis
    Stream -->|item changes| ES
    Stream --> History[("Hive · HDFS · HBase<br/>History and experiment facts")]
    History --> Jobs["Spark jobs<br/>Recall · training · attribution"]
    Scheduler["Airflow · algorithm runner"] -->|scheduled jobs| Jobs
    Jobs -->|staging| ES
    Jobs -->|artifacts| Models
    Console -->|switch alias| ES
    classDef app fill:#dcf1ff,stroke:#267a9a,color:#133452
    classDef state fill:#e2f5eb,stroke:#278565,color:#104532
    classDef job fill:#fff2d6,stroke:#bb8234,color:#6b4616
    class API,Console,Rank app
    class PG,Models,Redis,ES,Kafka,Outbox,History state
    class Stream,Jobs,Scheduler job
```

[Download the Cluster architecture diagram](doc/openrec_cluster.jpg)

Hot and New share the `openrec_daily_recall` DAG. Spark computes a table per
algorithm and writes to a staging index. The console checks document counts,
blocks writes and switches the active alias. Both boards support rollback.

For New, data-processor also updates `openrec-recall-new-live` from item mutations
on Kafka. The serving reader combines this index with `openrec-recall-new-active`.
A move, disable or delete hides an older entry even after a rollback. Keep the
live index out of release retention. The distribution passes the Elasticsearch
password and CA to the stream processor. The server only needs read access to
the recall indexes.

In **召回索引**, select Hot or New and enter a scene to preview the online candidates.
The following requests use the same reader as the demo and record no impressions.

```bash
curl -fsS 'http://127.0.0.1:8095/api/recall/preview/hot?scene=scene_0&size=10'
curl -fsS 'http://127.0.0.1:8095/api/recall/preview/new?scene=scene_0&size=10'
```

`./deploy/cluster/verify/entity_delete.sh` exercises insert and ID-only delete in a
unique scene. It checks the New preview, Redis entities and Hive history.
Visibility times include the polling interval.

Online readers follow the active alias during each daily publication.

```mermaid
sequenceDiagram
    participant A as Airflow
    participant R as rec-algorithm runner
    participant S as Spark recall job
    participant C as rec-console
    participant E as Elasticsearch
    participant O as rec-server

    A->>R: Submit one configured daily recall job
    R->>S: spark-submit with business date and revision
    S->>C: Prepare versioned staging index
    C->>E: Create mapping and physical index
    S->>E: Bulk-write recall documents
    S->>C: Activate with expected document count
    C->>E: Refresh and validate count
    C->>E: Atomically switch active alias
    O->>E: Continue querying the stable active alias
    C->>E: Retain active and rollback versions
```

## Optional application replicas

Start a fresh Cluster with `OPENREC_HA=true ./deploy/start.sh cluster` from the distribution root.
Review the [deployment and recovery steps](../../docs/reliability.md) first.

```mermaid
flowchart LR
    Client["Demo · SDK · operators"] --> Gateway
    Tasks["Airflow · algorithm runner"] --> Gateway
    Gateway["HAProxy<br/>openrec-gateway"] -->|13579| Serving
    Gateway -->|8095| Control
    Gateway -->|8123| Inference
    subgraph Serving["Recommendation"]
      S1["rec-server"] --- O1[("Outbox 1")]
      S2["rec-server-peer"] --- O2[("Outbox 2")]
    end
    subgraph Control["Management"]
      C1["rec-console"]
      C2["rec-console-peer"]
    end
    subgraph Inference["Ranking"]
      R1["rank-engine"]
      R2["rank-engine-peer"]
    end
    Control -->|metadata · locks| PG[("PostgreSQL")]
    Serving -. revisions .-> PG
    O1 --> K[(Kafka)]
    O2 --> K
    Inference -. model revisions .-> PG
    Inference --> M[("Model artifacts<br/>and feature files")]
    classDef app fill:#dcf1ff,stroke:#267a9a,color:#133452
    classDef state fill:#e2f5eb,stroke:#278565,color:#104532
    class S1,S2,C1,C2,R1,R2 app
    class O1,O2,K,PG,M state
```

The three ports stay unchanged. The gateway checks recommendation readiness on
`/ready`, keeps runtime operations on a primary with a backup via `/ready/runtime`,
and balances scoring across healthy rank engines. Console and server calls to other
replicated services also use the gateway. Each server replays its own outbox.
Prometheus scrapes each server and ranker directly so one healthy replica cannot
hide a failed peer. The example uses one Docker host, one ingress and one
application database. Infrastructure redundancy remains a deployment decision.

## ownership

Each layer has one responsibility:

| Layer | Owner | Responsibility |
|---|---|---|
| Infrastructure | `bigdata-platform` | Kafka, HDFS, Hive, Spark, Flink, Redis, Elasticsearch, Airflow |
| Online services | `rec-server`, `rank-engine` | Recommendation and ranking service containers |
| Recall control | `rec-console` | Recall index preparation, activation, retention, switching, and rollback |
| Offline jobs | `rec-algorithm` | Spark recall computation and staging-index writes |
| Streaming pipeline | `data-processor` | Kafka to Redis, Elasticsearch and Hive-backed storage |
| Business workflow | `deploy/cluster/airflow` | Bootstrap verification, daily recall publishing, and rollback orchestration |
| Composition | `cluster` | Build, initialize, start, verify, and stop the complete example |

The example Compose file uses `include`; it does not duplicate service build or runtime settings.
Airflow communicates through normal service protocols on `openrec-bigdata`. It has no Docker socket
and does not manage containers.

## quick start

Install JDK 21 and set `JAVA_HOME` or `OPENREC_JAVA21_HOME` to its installation directory.
All Java source builds and the Web Demo use this JDK; a second JDK is not required.

From the workspace root:

```shell
./openrec/deploy/start.sh cluster
```

### If an application port is occupied

Startup checks the four host TCP ports before preparing models or starting services.
A conflict leaves running services untouched. Both modes use
[the shared startup helpers](../common/startup.sh) for port checks, isolated
Java builds, optional embeddings, application startup and the Web Demo. On hosts
with `flock`, a second launcher for either mode exits while the first is starting
from the same distribution checkout. Cluster keeps its own Spark, Hive and
Airflow initialization and failure diagnostics.

- For an existing Cluster, check `curl -fsS http://127.0.0.1:13579/ready`
  and `docker compose -f openrec/deploy/cluster/docker-compose.yml ps`. To apply
  updated sources, run `./openrec/deploy/stop.sh cluster --keep-platform` and then
  start Cluster again.
- If Standalone owns a port, use `./openrec/deploy/stop.sh standalone` before switching.
- For any other listener, inspect `docker ps` and
  `ss -lntp '( sport = :13579 or sport = :12345 or sport = :8123 or sport = :8095 )'`
  before deciding which service to move or stop.

### Optional CPU placement

The default leaves CPU placement to Docker. On a large local Linux host with
multiple NUMA nodes, try a shared set of 24 physical cores for the four online
services. This affects CPU affinity only. It neither reserves cores nor binds
memory. Run from the workspace root.

```shell
OPENREC_CLUSTER_CPU_LAYOUT=shared ./openrec/deploy/start.sh cluster
```

The `split` option gives rec-server 8 cores, rank-engine 4, Elasticsearch 10
and Redis 2 on the same node. Both options use one hardware thread per core
and need at least 48 available physical cores across nodes, including 24 on
one node. Missing topology information, a remote or unverified Docker daemon,
an unsupported cpuset or a smaller host leaves placement to Docker.

To assign Docker CPU lists directly, leave `OPENREC_CLUSTER_CPU_LAYOUT` unset
and export any of `OPENREC_CLUSTER_REC_CPUSET`, `OPENREC_CLUSTER_RANK_CPUSET`,
`OPENREC_CLUSTER_ES_CPUSET` and `OPENREC_CLUSTER_REDIS_CPUSET`. These names
also work with the individual Compose assemblies. The presets are resolved by
`start.sh`. They leave Kafka, Spark, Airflow and the offline runner unrestricted.
The [placement experiment](../../benchmark/results/v0.2.3-dev/cluster-placement/README.md)
describes the additional controls used for measurement.

See also the [Cluster burst runs](../../benchmark/results/v0.2.3/burst/README.md).
After a restart or a gap in demand, `/ready` reports the initial graph admission
limit. Inspect the [ramp settings](../../docs/recommendation-readiness.md#cluster-startup-under-burst-traffic)
and validate both warmup and timed phases on your host.

### Startup options

Rank-engine reads item and user startup models from `rank-engine/conf/models.yaml`.
Both default to LR. To try different families without editing the file, run

```shell
ITEM_MODEL_TYPE=lightgbm USER_MODEL_TYPE=fm ./openrec/deploy/start.sh cluster
```

Published versions take precedence for their respective targets.
See [startup model selection](../../docs/initialization.md#ranking-model-selection).

For a mainland-China development host that cannot reliably reach Docker Hub or PyPI, select the
local mirror defaults without exporting variables manually:

```shell
./openrec/deploy/start.sh cluster --local
```

`--local` uses the official `pytorch/pytorch:2.10.0-cuda12.8-cudnn9-runtime` serving base
and the Tsinghua PyPI mirror for serving, training, Spark and the console. Offline training retains its separate Aliyun PyTorch 2.8
base because the Spark runner copies `/opt/conda`, which is absent from the new serving image.
Explicit `RANK_BASE_IMAGE`, `RANK_PIP_INDEX_URL`, `RANK_TRAINING_BASE_IMAGE`,
`RANK_TRAINING_PIP_INDEX_URL`, `SPARK_PIP_INDEX_URL` and `CONSOLE_PIP_INDEX_URL` environment values still take precedence when a different
local registry or package mirror is required.

If the workspace Maven cache contains inaccessible files or directories, startup automatically
uses `.cache/maven-repository-<uid>`. Set `OPENREC_MAVEN_REPO` to select another writable cache;
an inaccessible explicit path fails the prerequisite check. Once platform startup begins,
a failure saves recent application, Airflow, Hive and streaming logs under
`.runtime/logs/` before cleanup. A previously running platform is kept up.
GitHub CI uploads the diagnostics.

The cluster CI runs functional acceptance with `RECOMMEND_DEADLINE_MS=10000` and
`OPENREC_GRAPH_NODE_TIMEOUT_MS=1000`, because all infrastructure shares the hosted runner.
The latter raises shorter item/user graph node deadlines through the serving-graph API;
it preserves larger deadlines, graph edges, recall configuration and failure policies.
The checks require nonempty recommendations and rank scores. Required recall channels are verified
using successful, nonempty pre-selection `recallDiagnostics`, not membership in the final top-N.
Normal startup retains the online graph deadlines and the 1000 ms request budget. To reproduce
the CI budgets locally, pass both variables when invoking `start.sh --local`. `--local` changes
image/package-source defaults; both modes build workspace source and execute the same DAG. It
does not isolate data, regenerate a valid cached model, or apply CI resource limits. See
[CI/local differences](../../docs/ci.md#reproducing-cluster-ci-locally) for the full comparison.

The bootstrap DAG requests authenticated server-side recommendation warmup, then waits for
`/ready` before its recommendation smoke task. Warmup has independent request/node budgets and
must be followed by three successful rounds with the deployment's normal budgets. Probes do not
write synthetic exposures. `/health` remains a liveness check so data import, graph activation and
model preparation can complete while recommendation traffic is blocked with 503. The configured
fixture user also enables automatic warmup of the default item and user graphs after a rec-server
container restart. If you skip bootstrap, [warm both routes](../../docs/recommendation-readiness.md#restarting-rec-server-alone)
before sending user recommendation requests.

The command performs the complete cold-start path:

1. Builds and starts the `bigdata-platform` cluster preset with [OpenRec overrides](../platform), then runs its infrastructure smoke tests.
2. Builds the SDK, Spark feature processor, sample loader, and Web Demo in `.runtime/build`.
3. Installs the OpenRec Hive entity tables and submits the Spark streaming processor.
4. Loads bootstrap entities and behavior into Redis, plus sample recall aliases and vectors into Elasticsearch.
5. Builds and starts `rec-server`, `rank-engine`, the recall runner, and `rec-console` containers.
6. Triggers the `openrec_cluster_bootstrap` Airflow DAG and waits for success.
7. Starts the Web Demo only after the complete recommendation chain passes.

For an opt-in live feature trial, export `FEATURE_DELTA_SECONDS=1` before
starting Cluster. The launcher passes it to the Spark driver and rank-engine.
Keep the ordinary full refresh enabled for reconciliation. The default
value of zero leaves incremental writes and polling off. See the
[news visibility and load study](../../evaluation/results/v0.2.3-dev/news/delta.md)
for measured latency, tradeoffs and Redis requirements.

The startup-triggered `openrec_cluster_bootstrap` DAG verifies:

- Kafka, HDFS, Hive, Spark workers, Redis, and Elasticsearch are reachable and ready.
- `rank-engine`, cluster-mode `rec-server`, the recall runner, and `rec-console` are healthy.
- Warmup reaches `/ready`; a real recommendation has healthy recall-node diagnostics and ranked candidates.
- A uniquely named user pushed to `rec-server` reaches Redis through Kafka and the Spark
  `data-processor`; unique data prevents a previous run from producing a false-positive result.

Run the feature golden comparison after the streaming processor is healthy:

```shell
bash openrec/deploy/cluster/verify/feature_parity.sh
```

This publishes the shared fixture directly to the Kafka `event` topic with deterministic mutation
envelopes and one ordering key per user, then compares Redis user and item snapshots with the
Python golden output. Direct Kafka publication deliberately preserves `occurredAt`, including the
fixture's out-of-order DELETE/INSERT pair; going through the Push API would replace it with request
arrival time and would not exercise mutation ordering. The live check allows two minutes
of delivery lag inside the 1-day and 30-day windows. It sends a future click to verify that
Redis excludes it from the current snapshot. Fixed-clock tests cover the exact window boundaries.

The same DAG directory defines `openrec_daily_recall` for `02:00 UTC`,
`openrec_daily_user_recall` for `02:30 UTC`, and the manual `openrec_recall_rollback` DAG. New DAGs
are paused by default, so enable the required daily DAGs in Airflow when publication should begin.
Bootstrap does not run them: the item DAG submits hot/new/`item_cf_i2i`/`content_i2i`/
`user_cf_u2i`/`item_seq_emb`/`text_search`, while the user DAG submits `user_cf_u2u`/`content_u2u` and the
internally named `user_als_u2u` ALS job, which publishes the `user-als-u2u` serving table consumed
as `user_als_u2u`, plus `text_search` with `target_type=user` publishing `user-search`.
Item `text_search` publishes `item-search`. Both read cumulative partitioned Hive data through `rec-algorithm-runner`, publish
versioned Elasticsearch indexes and check their serving aliases. The sequence embedding publisher
activates all its scenes together. The DAG checks every alias returned in the job's
`sequence_aliases` against `GET /api/recall/sequence-aliases`. An empty list fails the check.
Other scenes keep their previous sequence indexes.
Other publishers use the console activation API.

Startup writes the dataset's sample identity and queries to `probes.json` in the DAG config
volume. To override a sample, pass e.g. `{"probe":{"userId":"qa","scene":"home","query":"books"}}`
in the DAG run configuration. Choose an identity with data for the enabled channels.
With `{"probe":null}` or no configured sample, the task still checks every alias and reports
`online=skipped`. The probes never clear Redis exposures. Cluster synthetic exposures must
stay disabled. For sequence vectors, use a fresh revision when input or trained vectors change.
Cumulative and training readers break mutation ties by milliseconds and then prefer DELETE.
A seconds-based training cutoff includes all mutations in that second.

The ODS entity tables remain immutable daily partitions, while a daily recall run reads every
partition through its business date. Cumulative recall and business analytics use `eventId`
to resolve retries and mutations. A legacy trace without an event ID is scoped to the user,
item, scene, action and event time. Repeated user and item records collapse to their latest
as-of snapshot.
This preserves cheap partitioned ingestion without incorrectly training recall on only one day.

After the cluster is running, execute the dedicated end-to-end acceptance without lengthening every
normal startup:

```shell
./openrec/deploy/cluster/verify/daily_recall.sh
# Optional reproducible backfill/re-run:
./openrec/deploy/cluster/verify/daily_recall.sh 2026-08-21 r002
```

It writes deterministic item/event data through the real Push API, waits for the Hive ODS
partitions, triggers Airflow with an explicit business date and revision, and requires non-empty
Hot, New and similarity indexes, exact active aliases and online recommendation
diagnostics. Runs for the current UTC date also check both board previews through
rec-console. A historical New release can be valid even when its items are outside
the graph's freshness window.

In rec-console, open **Airflow 自动化** to find daily recall, model training, rollback and
cluster maintenance workflows. Select a DAG to pause or enable it, trigger runs, inspect task
dependencies and read run logs. Under **每日召回**, select **物品召回** or **用户召回** and open
**调度配置**. Their independent version histories cover cron, ordered algorithms, default revision, retention,
and retry settings through the shared `openrec-dag-config` volume. Airflow mounts that
configuration read-only; the Python DAG source remains read-only and arbitrary Python editing is
not exposed in the browser.

The **Runtime 方案** tab under [在线AB实验](../../docs/online-experiments.md) reads the active online graph from rec-server, renders its
node and edge topology, edits individual node settings, and publishes a complete graph snapshot.
rec-server performs the final structural and Java-class validation before atomically applying it;
accepted versions are retained by rec-console for rollback.

### rank model lifecycle acceptance

The manual `openrec_rank_model` DAG reads cumulative Hive partitions through the requested business
date, removes events for deleted items, prepares samples with a four-core Spark submission, trains
an LR, FM, or LightGBM artifact with the selected global features in rec-algorithm's offline CPU
subprocess, evaluates its held-out AUC gate,
and retains the immutable version. Publication is a separate action in rec-console; the DAG
never changes the online model. `scene=global` trains from all scenes. `openrec_rank_model_rollback` defaults to the previous
successful distinct activation across scenes for the requested `target_type` (default `item`).
Pass a training scene and `target_version` to select an evaluated release explicitly.

Run the deterministic two-version acceptance after the cluster is healthy:

```shell
bash openrec/deploy/cluster/verify/rank_model.sh 2026-08-21
```

The script submits LR and FM training through the console API using distinct feature subsets
and a global scope over two fixture scenes. It stops rank-engine before catalog access and training,
verifies both models finish while inference remains stopped and the active release is unchanged,
then restores inference and explicitly publishes versions and checks fitted sidecars, release metadata and checksums, FM scores returned through the
rec-server online DAG, and rollback to the LR version. Model releases are also visible under the
rec-console **排序模型** page. The script also verifies the retired `/model/train` endpoint
returns 404 and that the rolled-back version survives a rank-engine restart.

Deploy the updated rec-algorithm runner, rec-console and rank-engine together. Catalog endpoints
`/features` and `/features/validate` now belong to the runner. Runtime releases live in the shared
model volume, independently of the [bootstrap model](../../model) artifacts. Compose runs
`rank-artifact-init` to give Spark ownership of existing release/training directories; it leaves
online activation records unchanged. When using `--no-deps`, run that init service explicitly.

`start.sh --local` supplies separate serving and training bases plus the local pip mirror.
Changing `RANK_BASE_IMAGE` no longer implicitly changes the training base.
Override training builds with `RANK_TRAINING_BASE_IMAGE` and `RANK_TRAINING_PIP_INDEX_URL`.
`RANK_RUNNER_CPUS=4`, `RANK_RUNNER_MEMORY=8g` and `RANK_TRAINING_THREADS=2` bound the offline
runner. Spark distributes sample preparation; current model parameter training remains on the
driver and must fit its memory budget.

Validate the rec-console business-analysis dashboard with isolated deterministic events:

```shell
bash openrec/deploy/cluster/verify/data_analytics.sh 2026-08-21
```

This checks the real Push → Kafka → Spark → Hive → rec-console path for PV/UV CTR, PV/UV CVR,
active-item count, and GMV (`quantity × price`).

Startup aborts and cleans up if any phase fails. On success, the main endpoints are:

| Service | URL |
|---|---|
| Web Demo | `http://127.0.0.1:12345` |
| rec-server | `http://127.0.0.1:13579` |
| rank-engine | `http://127.0.0.1:8123` |
| rec-console | `http://<host>:8095` |
| rec-console API | `http://<host>:8095/docs` |
| Airflow | `http://127.0.0.1:8091` |
| Spark | `http://127.0.0.1:8083` |
| Flink | `http://127.0.0.1:8087` |

## stop and restart

Stop everything owned by this cluster example while retaining Docker volumes:

```shell
./openrec/deploy/stop.sh cluster
```

Stop the business applications and streaming job while keeping the infrastructure running for a
faster restart:

```shell
./openrec/deploy/stop.sh cluster --keep-platform
```

Only an explicit platform volume deletion removes persisted data:

```shell
./openrec/deploy/platform/platform.sh cluster down -v
```

The cluster stop command does not touch `standalone` processes or containers.

## standalone compared with cluster

| Concern | standalone | cluster |
|---|---|---|
| Infrastructure preset | Redis and Elasticsearch | Complete distributed platform |
| Runtime and console state | Two independent local SQLite stores | Shared application PostgreSQL |
| Serving instances | One, restart from snapshot | One by default, two per service behind HAProxy with `OPENREC_HA=true` |
| A/B observations | In memory, bounded | Per-server SQLite outbox, Kafka and Spark reports |
| Push path | rec-server writes Redis directly | rec-server publishes to Kafka |
| Processing | Not required | Spark data-processor writes Redis, Elasticsearch and Hive-backed storage |
| Ranking service | Disabled | rank-engine container |
| Airflow workflow | Not required | Bootstrap, daily recall, model release, and rollback DAGs |
| Default artifact bootstrap | Hash-validated `openrec/model/` reuse or rebuild | Same validated bootstrap bundle; runtime releases are separate and do not overwrite repository defaults |
| Recall publishing | `openrec/model/recall` import | Spark staging writes with `rec-console` version control |
| rec-server profile | `standalone` | `cluster` |
| Exposure collection | Synthetic exposure enabled | Synthetic exposure disabled; browser reports cards visible at least 50% through Push API |

Both examples use the same rec-server image, serving DAG, Redis/Elasticsearch schema, sample loader,
and Web Demo. Runtime configuration selects the deployment behavior.

## troubleshooting

Inspect each ownership layer independently:

```shell
./openrec/deploy/platform/platform.sh cluster ps
./openrec/deploy/platform/platform.sh cluster logs airflow-api-server spark-master kafka-1
docker compose -f openrec/deploy/cluster/docker-compose.yml ps
docker compose -f openrec/deploy/cluster/docker-compose.yml logs rec-server rank-engine rec-algorithm-runner rec-console
docker exec spark-master cat /tmp/openrec-data-processor.log
```

Application build output, Web Demo logs, and PID state are isolated under
`openrec/deploy/cluster/.runtime/`. Airflow DAG source remains under
`openrec/deploy/cluster/airflow/dags/` and is mounted read-only by the platform.

See the [distribution architecture](../../docs/architecture.md#feature-and-model-lifecycle) for
feature/model ownership and publication boundaries, and [CI](../../docs/ci.md) for acceptance coverage.


Optional semantic recall: configure the local model mount and GPU as described in
[the vLLM infrastructure guide](https://github.com/open-rec/bigdata-platform/blob/master/vllm/README.md), then export
`EMBEDDING_ENABLED=true` before starting this profile. Startup verifies online/offline
embedding compatibility and initializes `item_title_emb.csv` into the Qwen aliases.
Default startup does not require vLLM or GPU. Graph overrides from previous deployments
need the new query timeout/configuration. Direct component Compose deployments must
initialize candidate vectors separately before enabling online query embeddings.

### Scheduled title-vector recall

`openrec_daily_recall` (02:00 UTC) excludes `query_title_emb` by default and builds
the CPU recall tables. `openrec_daily_user_recall` (02:30 UTC) covers all four user-graph tables.
Title generation uses the cumulative item snapshot and the shared vLLM service; deploy
with `EMBEDDING_ENABLED=true` and the model mount/GPU settings documented in
[the vLLM component](https://github.com/open-rec/bigdata-platform/blob/master/vllm/README.md). The runner, rec-server and
rec-console must use the same embedding model/dimensions.

Cluster and GitHub CI disable online query encoding and scheduled title generation by
default because vLLM requires GPU resources and Qwen model weights, which are costly
to provision on GitHub runners. BM25 `item_search` / `user_search` remains available.
On a local GPU host, configure the vLLM model mount, provide matching title vectors,
set `EMBEDDING_ENABLED=true`, and start cluster. To also refresh title vectors daily,
add `query_title_emb` to `openrec_daily_recall` in rec-console and publish that config.
Previously published configs are preserved; remove `query_title_emb` from those lists
when migrating an existing installation to CPU-only operation.

The title index is global: `query-title-emb-index`. rec-console manages its versioned
staging indexes, activation and rollback (`algorithm=query-title-emb`). Scheduled releases
and optional CSV bootstrap share this alias; bootstrap detaches the actual prior index
before adding its replacement. Airflow checks the active release and positive successful
recall diagnostics, rather than demanding that every channel appear in final Top-N.

Rebuild rec-algorithm and rec-console with these companion changes and load the updated
DAG templates. Existing custom/published DAG configs retain their explicit algorithm lists;
add `query_title_emb` through the console and publish a new configuration version to enable
it there. A disabled embedding provider or failed generation is a task failure, not a
successful empty release. No changes to user-event ingestion are included in these jobs.

Default artifact initialization uses the CPU bundle (v20) and requires no Qwen
weights or transformers. Existing verified `item_title_emb.csv` is preserved during
rebuilds. To enable query embedding, provide matching precomputed title vectors
and the inference service; the default bootstrap does not generate language vectors.

## Raw-data initialization

Both modes accept `OPENREC_DATA_DIR` and `OPENREC_MODEL_ROOT`. Missing or stale
model bundles are rebuilt from raw CSVs before import. Mode-specific initialization
lives in each mode’s `init.sh`, with a shared Java storage loader. See
[initialization inputs, reuse rules, and existing-data behavior](../../docs/initialization.md).
