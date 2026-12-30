# Run Standalone or Cluster

[OpenRec](../README.md)

Run commands from the distribution root after checking out the components. Keep the sample credentials and exposed ports on a trusted development network.

For a sample deployment without a local build toolchain, see the [workspace instructions](workspace.md).

## Deployment modes

| Concern | Standalone | Cluster |
|---|---|---|
| Primary use | Evaluation, development, small-to-medium integration | Distributed integration, training and publication |
| Ingestion | Direct Redis writes | Versioned Kafka mutations |
| New arrivals | Published Elasticsearch snapshot | Daily snapshot plus live item changes from data-processor |
| Historical storage | Bundled source data | HBase and partitioned Hive/HDFS data |
| Processing | Local loader and algorithms | Spark/Flink streaming and Spark batch jobs |
| Recall release | Local import to Elasticsearch aliases | Airflow + Spark + rec-console validation and activation |
| Ranking | Model scoring bypassed by default | Trained, evaluated, versioned rank models |
| Control plane | Monitoring, entities, experiments and serving graph | Full graph, recall, Airflow, analytics, model, and experiment operations |
| Runtime metadata | Embedded SQLite volumes | [Shared PostgreSQL and optional application replicas](reliability.md) |
| Required host resources | Developer workstation | Dedicated integration host or CI runner |

Use a separate host or stop standalone before switching modes. After the [component checkout](../README.md#quick-start), start the cluster on a host sized for the [full platform](../deploy/cluster).

```bash
./deploy/start.sh cluster
```

The following optional acceptance checks create or update test data in a running cluster.

```shell
./deploy/cluster/verify/daily_recall.sh
./deploy/cluster/verify/entity_delete.sh
./deploy/cluster/verify/feature_parity.sh
./deploy/cluster/verify/data_analytics.sh
./deploy/cluster/verify/rank_model.sh
```

See the [cluster guide](../deploy/cluster) for prerequisites, startup ownership, endpoints, failure
diagnosis, and shutdown behavior.
For the local image/mirror configuration, start cluster with `./deploy/start.sh cluster --local`.
Standalone startup does not need this flag.
Sample recall imports reserve the `r000` prefix. Scheduled daily publications start at `r001`.
This keeps same-day fixture indexes separate from immutable offline releases.

## Raw-data initialization

Both modes accept `OPENREC_DATA_DIR` and `OPENREC_MODEL_ROOT`. Missing or stale
model bundles are rebuilt from raw CSVs before import. Mode-specific initialization
lives in each mode’s `init.sh`, with a shared Java storage loader. See
[initialization inputs, reuse rules, and existing-data behavior](initialization.md).

See the [tool directory guide](../scripts/README.md) for initialization, runtime checks, CI, and release commands.

### Local source regression with existing images

Use `./deploy/start.sh standalone --reuse-images` or `./deploy/start.sh cluster --reuse-images`
when compatible application and infrastructure images already exist locally. This mode compiles
current Java services and frontend assets, mounts Python sources, and refreshes the Spark algorithm
ZIP. It never builds or pulls images; missing images cause startup to fail. Node.js/npm are needed
for the local frontend build. Dependency or Dockerfile changes require an explicit image rebuild.
The [autotest runner](../autotest) uses this mode by default for `--start` and `--restart`.
Pass `--build-images` to build images during startup.

## Feature and model lifecycle

The [model module](../model) owns the canonical feature catalog and the default rank and recall
bundle. rec-algorithm and data-processor carry validated copies of the feature definitions.
Both modes generate missing artifacts locally. Stable releases starting with v0.2.2 also offer
an optional CPU bundle via `python3 model/bundle.py download` after component checkout.
Runtime training versions stay in the shared model artifact volume.
rec-console selects supported LR/FM/LightGBM feature subsets and triggers Airflow. rec-algorithm prepares
samples with Spark and trains/evaluates in an isolated offline process. rank-engine only loads
published versions and performs online inference. Training never automatically publishes.

Feature implementation and backfills remain engineering tasks. See the
[cluster model lifecycle guide](../deploy/cluster/README.md#rank-model-lifecycle-acceptance) for
independent training/publication, coordinated component upgrades and local-image validation.
