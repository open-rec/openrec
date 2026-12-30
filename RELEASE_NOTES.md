# OpenRec v0.2.8

## Try a recommendation with Docker Compose

Download `openrec-workspace-0.2.8.tar.gz` and its SHA-256 file from this release.
The workspace includes the seven pinned component snapshots, Java applications
and a validated model for the sample dataset. Docker builds the services locally from the
included sources. The first run downloads base images and dependencies.
Subsequent runs can reuse cached layers. No registry account is needed. See the [host requirements](https://github.com/open-rec/openrec/blob/v0.2.8/docs/workspace.md)
for Linux x86-64, Docker Compose and disk space.

```bash
sha256sum --check openrec-workspace-0.2.8.sha256 &&
  tar -xzf openrec-workspace-0.2.8.tar.gz &&
  cd openrec-workspace-0.2.8 &&
  ./doctor.sh standalone &&
  ./start.sh standalone
```

Open the [Web Demo](http://127.0.0.1:12345) and choose **Why this item?**
to see which channels retrieved it. In the [console](http://127.0.0.1:8095),
inspect the same graph under **Online A/B tests**. Both interfaces follow the
browser language and remember an English or Simplified Chinese override.

## Try the same dataset in Cluster

Run `./stop.sh standalone --with-storage` before `./start.sh cluster`.
The workspace runs ranking and offline training on CPU. With a compatible
NVIDIA container runtime, `./start.sh cluster --gpu` selects GPU ranking.
Use the [source distribution](https://github.com/open-rec/openrec/blob/v0.2.8/docs/deployment.md)
for custom datasets, replay and application replicas. Use a trusted network for
sample credentials and ports.

## What was tested

Both CI jobs start from the same workspace using the commands above.
The release contains that workspace, the sample model, source and checksums.
GPU ranking requires a local build and is outside the CPU acceptance run.
See [validation](https://github.com/open-rec/openrec/blob/v0.2.8/release/VALIDATION.md)
and [component revisions](https://github.com/open-rec/openrec/blob/v0.2.8/release/COMPONENTS.md).

## Upgrade and rollback

Stop the previous version with its own scripts. Back up configuration, model
artifacts and persistent data before switching versions. Unpack into an empty
directory. The recommendation API, Kafka mutation envelope, feature catalog 19
and bootstrap build 21 remain unchanged. Use only trusted model artifacts.
A new directory can still reuse named Docker volumes. For isolated testing use
a separate Docker host. To roll back, stop this version, restore the previous
images and configuration, and restore matching data backups when required.
