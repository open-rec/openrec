# Try OpenRec from a prebuilt workspace

The v0.2.8 workspace runs the sample on a single Linux x86-64 host.
A release workspace contains all seven component snapshots, a checked sample model,
and prebuilt Java programs for the loader, Web Demo and Spark job. Docker Compose builds
the OpenRec services from the included sources. The first run requires network
access for base images and dependencies. Docker checks the build inputs on every
start and can reuse unchanged layers. Use the [source setup](deployment.md) to change the
data, train at startup, use HA or replay events.

## Prepare the host

Use a local Linux Docker engine with host networking, Docker Compose v2.20 or
later, Bash, curl, Python 3.10+, GNU coreutils, tar and gzip. Docker access and
a writable directory are required. No local JDK, Maven, Git, Node.js or Python
packages are needed to run the archive.

| Mode | Suggested starting resources | When to choose it |
|---|---|---|
| Standalone | 4 CPUs, 8 GiB RAM, 15 GiB free | Try a recommendation, inspect a card, edit the graph |
| Cluster | 12 CPUs, 32 GiB RAM, 60 GiB free | Run the streaming pipeline, offline jobs and ranking service |

These estimates are planning guidance. Check free space on the Docker data disk
as well as the extraction volume. Use a trusted development host. The sample
publishes service ports and uses demonstration credentials.

## Run the sample

Download the matching `openrec-workspace-<version>.tar.gz` and `.sha256` files
from the [v0.2.8 release](https://github.com/open-rec/openrec/releases/tag/v0.2.8).

```bash
version=0.2.8
name="openrec-workspace-$version"
sha256sum --check "$name.sha256" &&
  tar -xzf "$name.tar.gz" &&
  cd "$name" &&
  ./start.sh standalone
```

Start with **Standalone**. When you see the ready message, open the
[Web Demo](http://127.0.0.1:12345) and choose **Why this item?** on a card.
Open [Online A/B tests](http://127.0.0.1:8095), select **Runtimes** and compare
`item_cf_i2i` with `content_i2i`. Both pages follow your browser language and
remember your choice separately for each site.

Run one mode at a time. To try **Cluster** instead, stop Standalone and run

```bash
./stop.sh standalone --with-storage
./start.sh cluster
```

Cluster starts the platform, waits for Hive and Airflow, starts the streaming
job, imports the sample and validates the bootstrap workflow. Ranking and offline
training use CPU by default in this workspace. `./start.sh cluster --gpu` requests
one NVIDIA device for ranking. It needs an NVIDIA container runtime and a compatible GPU.

## Diagnose a startup

- `./doctor.sh standalone` or `./doctor.sh cluster` checks the selected mode without
  starting, stopping or downloading anything. The launcher runs the same checks
  automatically, including Compose bindings and the Web Demo port.
- Use `--local` in either mode to select mainland mirrors for supported public
  images and build dependencies. `OPENREC_JRE_IMAGE` selects the Java 21 runtime.
  If a download or build fails, retry the same start command. The launcher builds
  infrastructure first so the training service can use the local Spark image.
  Images tagged under `localhost/open-rec/openrec` are local to the Docker engine.
  No registry server or OpenRec registry login is required.
- The Web Demo logs are available with
  `docker logs "`(cat openrec/deploy/cluster/.runtime/web.cid)"`. Substitute
  `standalone` for the other mode. Cluster stores failure logs under
  `openrec/deploy/cluster/.runtime/logs/`.
- Stop Cluster with `./stop.sh cluster`. Stop Standalone with
  `./stop.sh standalone --with-storage`. Both retain Docker volumes. Repeated
  runs can see previous feedback and configurations.

## Build a matching workspace

Maintainers run `scripts/release/package-workspace.sh` from a full source checkout
after building `dist/openrec-model-<version>.zip` and its checksum. The build host
needs Git, rsync, Maven and JDK 21. A stable build requires immutable component
pins. A `-dev` build uses local non-ignored source files and is for local tests only.

The [release workflow](ci.md) publishes the workspace and model that passed both
startup checks. To reproduce a run, verify the checksum and unpack the workspace
into a fresh directory. The source snapshots are fixed for the release. External
base images and package repositories may change over time.
