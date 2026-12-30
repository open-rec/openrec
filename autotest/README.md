# OpenRec autotest

Run functional regression tests against an isolated [standalone](../deploy/standalone) or
[cluster](../deploy/cluster) deployment. The module ships with the distribution and uses its
[component manifest](../release/openrec.json), sample data and deployment scripts.
Use a separate, fresh deployment for performance measurements.

## Quick start

Run from the distribution root in the usual workspace, with `openrec/` and the component
directories side by side. Use the sample data and the model artifacts prepared by startup.
Only one mode should be active in a workspace. Pick the command matching the running services.

```bash
./autotest/run.sh standalone
./autotest/run.sh cluster
```

Smoke requires Bash, Python 3.10+, local Docker access and a running deployment.
It checks the active mode before changing data, verifies readiness, recall diagnostics and
ranking behavior, and tests user creation and deletion. It temporarily moves the sample
user's Redis exposure key and restores the previous state in a cleanup step.

**Use disposable test data.** Full regression writes events, publishes recall indexes, trains
models and changes active versions. Test cleanup cannot erase all history. To inspect the
plan without contacting services, creating reports or changing data, add `--dry-run`.

```bash
./autotest/run.sh cluster --suite full --dry-run
```

## API and browser tests

Install the Python dependencies once. Activate the environment in each shell that runs
functional suites. API tests use pytest. Browser tests also need Chromium.

```bash
python3 -m venv autotest/.runtime/venv
source autotest/.runtime/venv/bin/activate
python -m pip install -r autotest/requirements-test.txt
python -m playwright install chromium
```

On minimal Linux hosts an administrator can install browser libraries with
`python -m playwright install-deps chromium`. Use `PLAYWRIGHT_BROWSERS_PATH` or
`--browser-path` for a shared browser cache. Preflight checks dependencies and launches
headless Chromium when needed before any requested shutdown, startup or fixture write.

| Suite | What runs after preflight |
|---|---|
| `smoke` (default) | Readiness, recommendation and data projection checks |
| `api` | Smoke, service APIs and Web Demo backend |
| `ui` | Smoke and Chromium interactions with the Web Demo and console |
| `full` | Smoke, cluster lifecycle checks when applicable, API, demo, UI and model UI groups |

```bash
./autotest/run.sh standalone --suite api
./autotest/run.sh standalone --suite full
./autotest/run.sh cluster --suite ui
./autotest/run.sh cluster --suite full --continue-on-failure
./autotest/run.sh cluster --case api --case demo
```

Repeat `--case` to override the suite's group selection. Smoke always runs first after any
startup. The runner removes duplicates and preserves order. Functional groups are `api`,
`demo`, `ui` and `models-ui`. See the [coverage matrix](COVERAGE.md) for individual checks
and limitations.

### Cluster lifecycle checks

Cluster `full` invokes the existing acceptance scripts in sequence.

| Group | Script |
|---|---|
| `entity-delete` | [Entity deletion](../deploy/cluster/verify/entity_delete.sh) |
| `feature-parity` | [Feature parity](../deploy/cluster/verify/feature_parity.sh) |
| `analytics` | [Business analytics](../deploy/cluster/verify/data_analytics.sh) |
| `daily-recall` | [Daily recall and publication](../deploy/cluster/verify/daily_recall.sh) |
| `rank-model` | [Ranking model lifecycle](../deploy/cluster/verify/rank_model.sh) |

Bootstrap populates serving stores directly. To keep the Web Demo usable after daily recall
replaces the sample indexes, the cluster `full` plan includes `demo-history` before
`daily-recall`. It pushes 48 recent items and 145 clicks per scene for `scene_0` and `scene_1`.
These records remain in the test history. Explicit `--case` selections skip this preparation.
If you combine a daily release with browser tests manually, supply data for both scenes.

### Starting services from the runner

By default the runner uses existing services. `--start` starts the chosen mode with sample
data and requires stopped applications. **`--restart` stops applications for both modes**
before startup. Cluster shutdown passes `--keep-platform` and retains volumes.
See the deployment guides for the Docker, Java 21, Maven and Node.js prerequisites.

```bash
./autotest/run.sh standalone --start --suite full
./autotest/run.sh cluster --restart --suite full
./autotest/run.sh cluster --restart --build-images --local --suite full
```

The default startup reuses installed images with current source, freshly compiled Java and
frontend assets, and an updated Spark algorithm ZIP. Use `--build-images` to build images when
dependencies change. `--local` selects cluster download mirrors. The runner leaves service
deadlines unchanged and records any explicit functional test overrides in the report.

## Reports and isolation

Each invocation creates `autotest/.runtime/<UTC>-<mode>-<id>/`. Use `--output` to change the
parent directory. Run logs, browser traces and HTTP journals can contain test data. Keep them
private and out of version control.

| File | Contents |
|---|---|
| `index.html` | Local summary with group and case results |
| `results.json` | Manifest, available Git revisions, commands, timeouts and results |
| `junit.xml` | Group results for CI |
| `<group>-junit.xml` | Individual pytest results, including skips and fixture errors |
| `<group>.log` | Executed command and output |
| `<group>/<case>/` | HTTP journals, screenshots, page HTML, browser errors and traces |

A failure returns a nonzero exit code. Unsupported cases are reported separately.
`--continue-on-failure` permits independent functional groups to run after assertion failures.
Preflight, startup, smoke, lifecycle, fixture and cleanup errors block subsequent changes.
The default `--timeout` is 7,200 seconds per group and `--projection-timeout` is 90 seconds.
A forced stop can leave jobs running. Inspect Airflow before repeating an interrupted run.

The lock in `autotest/.runtime/` serializes runs from this checkout. Keep other checkouts,
scheduled jobs, benchmark traffic and parallel pytest workers off the same deployment.
Fixture teardown attempts to remove temporary entities and restore changed graphs and models.
Kafka, Hive, HDFS, version history, training artifacts and data published by lifecycle checks
can persist.

Smoke and pytest use the same service origins. Override the defaults with
`OPENREC_TEST_SERVER_URL` (13579), `OPENREC_TEST_WEB_URL` (12345),
`OPENREC_TEST_CONSOLE_URL` (8095) and `OPENREC_TEST_RANK_URL` (8123).
Point all clients and Docker at the same local deployment. The startup and cluster scripts
use their own configured ports. `--workspace` selects the parent of the `openrec/` checkout
and its siblings.

## Developing the tests

Quality CI runs the framework tests, prints both execution plans and collects both modes
without starting services. From the distribution root, run the following after activating
the test environment.

```bash
cd autotest
python -m unittest discover -s tests -v
python -m pytest integration --mode standalone --artifacts .runtime/collection --collect-only -q
python -m pytest integration --mode cluster --artifacts .runtime/collection --collect-only -q
```

For focused debugging on a dedicated running deployment, use
`python -m pytest integration/test_ui.py --mode standalone --artifacts .runtime/debug -k detail -vv`
from `autotest/`. Default pytest discovery includes offline tests only.

The [historical validation notes](history) came from the former `auto-test` repository.
Their local report paths describe those original runs. Use a new run to evaluate the current checkout.

## Reliability

Run from the distribution root. Build current component images and the distribution JARs
first. The suite uses Docker Compose, random loopback ports and a unique project for each
run. It stops and kills only services in that project and removes its volumes on exit.

```bash
./scripts/ci/build-components.sh
python3 autotest/run.py cluster --suite reliability
OPENREC_RELIABILITY_DATA=1 python3 autotest/run.py cluster --suite reliability
```

The first command after the build starts two real rec-server processes, HAProxy, PostgreSQL,
Elasticsearch and Redis. It verifies publication, database outage behavior, failover and
restart. The extended run needs the default data and model bundle prepared by Cluster startup.
It also starts two ranking services with independent state volumes, two consoles and
one disposable Kafka broker. The test starts with item LR and user FM, publishes
item FM, stops PostgreSQL and restarts one graph and ranking replica. It checks
local defaults during the outage, recovery of the item release and graph revisions,
the unchanged user default, ranked item and user responses, console history
and outbox replay after Kafka downtime and a JVM crash.
It does not run the streaming and batch stack. The elapsed times printed by polling checks
are observations from that run, not guarantees of uninterrupted service.

Use `OPENREC_TEST_JAVA_IMAGE`, `OPENREC_TEST_ES_IMAGE`, `OPENREC_TEST_KAFKA_IMAGE`, `OPENREC_TEST_RANK_IMAGE` or
`OPENREC_TEST_CONSOLE_IMAGE` for local image tags. The JVM uses the current JARs and the
Python services mount current sources. Their images must contain compatible dependencies.

### Cluster attribution

Use a disposable Cluster with the default fixture, no active experiments,
Spark streaming and the algorithm runner. Run from the distribution root after
installing the autotest dependencies.

```bash
cd autotest
python3 -m pytest integration/test_ha_attribution.py --mode cluster --artifacts .runtime/attribution
```

The test creates a cohort-limited experiment, waits for replica convergence, requests
24 lists, retries clicks, injects an unrelated request ID and verifies the Spark
report before stopping the experiment. This test writes real history. It leaves
the brokers and services running. The separate reliability suite injects outages
in a temporary deployment.
