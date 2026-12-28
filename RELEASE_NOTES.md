# OpenRec v0.2.4

This maintenance release brings Airflow administration into one console page,
checks both startup modes before expensive work and reorganizes the evaluation
tools. The serving and training components retain their v0.2.3 revisions.

## Operate Airflow from one page

Open **Airflow 自动化** in Cluster. Select a workflow to inspect its dependencies,
schedule, runs and logs. Edit, publish or roll back the daily item and user
recall configurations independently. Custom DAGs appear under **其他任务**.
The existing `/api/airflow` and `/api/dag-configs` routes remain available.

The DAGs and console share a [workflow catalog](https://github.com/open-rec/openrec/blob/v0.2.4/cluster/airflow/README.md#workflow-catalog).
CI checks the console snapshot against the distribution. The seven console
pages share request handling and confirmation dialogs. For upstream failures,
JSON clients can distinguish a timeout (504) from other gateway errors (502).
If a model activation loses its reply, verify the runtime state before retrying.

## Start and test a deployment

- Both launchers check port conflicts before preparing models. On hosts with
  `flock` they prevent concurrent launches from the same checkout.
- Existing `./benchmark/run.sh` and `./evaluation/run.sh` commands still work.
  For direct Python invocations, use the module paths in the
  [benchmark](https://github.com/open-rec/openrec/blob/v0.2.4/benchmark/README.md#module-layout)
  and [evaluation](https://github.com/open-rec/openrec/blob/v0.2.4/evaluation/README.md#module-layout)
  guides. For example, run `python3 -m benchmark.load.burst` from the distribution root.
- Performance and recommendation studies keep their original versions.
  This release makes no new throughput or ranking quality claims.

## Upgrade and rollback

1. Preserve the current checkout, console history, DAG settings and deployment
   overrides. Stop the active mode with its existing stop script before switching.
2. Check out v0.2.4 in a clean workspace. Run `./scripts/release/checkout-components.sh`
   to obtain the [pinned sources](https://github.com/open-rec/openrec/blob/v0.2.4/release/COMPONENTS.md).
   Deploy the new console and DAG sources together. Keep the existing volumes.
3. Start your usual mode. Check readiness, the active serving graph and, in
   Cluster, both daily workflow configurations. Standalone still runs without
   Kafka or Airflow. Feature catalog 19 and bootstrap build 21 are unchanged.

To roll back, stop v0.2.4, restore the previous checkout, matching console,
DAGs and saved settings, then restart the original mode. No storage schema
migration is required from v0.2.3.

The source archive and optional CPU model bundle each have a SHA-256 file.
Use the [model guide](https://github.com/open-rec/openrec/tree/v0.2.4/model)
to install or regenerate sample artifacts.
