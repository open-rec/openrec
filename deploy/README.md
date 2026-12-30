# Deploy OpenRec

Run the launchers from the distribution root after checking out the matching
[components](../docs/deployment.md). Choose one mode per host. Both modes serve
the [Web Demo](../web) on port 12345, the console on 8095 and rec-server on 13579.

| Goal | [Standalone](standalone/) | [Cluster](cluster/) |
|---|---|---|
| Check tools, resources and actual port bindings | `./deploy/doctor.sh standalone` | `./deploy/doctor.sh cluster` |
| Start | `./deploy/start.sh standalone` | `./deploy/start.sh cluster` |
| Stop applications, keep infrastructure running | `./deploy/stop.sh standalone` | `./deploy/stop.sh cluster --keep-platform` |
| Stop applications and infrastructure, retain volumes | `./deploy/stop.sh standalone --with-storage` | `./deploy/stop.sh cluster` |
| Rebuild local code with existing images | `./deploy/start.sh standalone --reuse-images` | `./deploy/start.sh cluster --reuse-images` |

The [prebuilt workspace](../docs/workspace.md) also exposes these commands at its root.
Pass `--local` in either mode for domestic mirrors. For Cluster, `--gpu` requests one NVIDIA device for ranking.
Set `CONSOLE_PIP_INDEX_URL` to override the console package index in either mode.
CI uses the default upstream sources. For two application replicas, read the
[HA guide](../docs/reliability.md) before setting `OPENREC_HA=true`.

## Layout

- [common](common/) owns preflight checks, isolated Java builds, readiness,
  application Compose and Web Demo lifecycle.
- [platform](platform/) overlays OpenRec settings on the independent
  `bigdata-platform` checkout. Inspect the effective configuration with
  `./deploy/platform/platform.sh standalone config --quiet`.
- Each mode owns its Compose file, initialization and checks. Cluster also
  owns [Airflow DAGs](cluster/airflow/), [replication](cluster/ha/) and
  [acceptance scripts](cluster/verify/).

## Upgrade from v0.2.6

Stop the running mode from the old checkout **before switching revisions**.
Keep Docker volumes and any custom inputs. Replace top-level mode launchers
with the commands above and use `deploy/platform/platform.sh` for infrastructure.
Old launcher aliases are removed. Runtime logs, builds and PID files are
isolated under `deploy/<mode>/.runtime/`. Start the new version with matching
component revisions. To roll back, stop the new deployment and use the earlier
checkout and its matching components. Restore a data backup if initialization
changed your input data.
