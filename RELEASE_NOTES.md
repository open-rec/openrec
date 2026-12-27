# OpenRec v0.2.2

OpenRec now ships the benchmark, regression runner and model tools in the
distribution. This source release pins seven components and includes an
optional sample CPU model ZIP. Both archives have SHA-256 checksums.

## First run

Use a fresh workspace with JDK 21, Maven 3.9+, Docker Compose v2, Python 3,
Bash, Git, curl and rsync. Clone the tag or unpack the source archive and
run the following commands from the distribution directory.

```bash
./scripts/release/checkout-components.sh
python3 model/bundle.py download   # optional before the first startup
./standalone/start.sh
```

Startup builds missing sample artifacts locally. Open the [Web Demo](http://127.0.0.1:12345)
or follow the [first request guide](https://github.com/open-rec/openrec/blob/v0.2.2/README.md#send-a-recommendation-request).
For distributed deployment use `./cluster/start.sh` on a separate integration host.

## Changes since v0.2.1

- Run `./benchmark/run.sh standalone` or `./benchmark/run.sh cluster` against a disposable
  deployment. The driver increases concurrency until throughput levels off, overload occurs
  or it reaches a limit. The [report](https://github.com/open-rec/openrec/blob/v0.2.2/benchmark/results/v0.2.2/README.md)
  compares matching loads within each mode. Cluster performs additional online model scoring.
- Run `./autotest/run.sh standalone` or `./autotest/run.sh cluster` after startup.
  The [autotest guide](https://github.com/open-rec/openrec/tree/v0.2.2/autotest) describes
  full API, browser and lifecycle tests. Full runs can modify or delete sample data.
- Vector recall reads keyword IDs from Elasticsearch doc values. Redis item decoding
  and ranking payloads use less work. Rank-engine verifies model compatibility before
  accepting compact requests. Completed graph nodes release their timers immediately.
- Compose uses 20 blocking API threads. On large local multi-node Linux hosts,
  Standalone can place both serving JVMs on 24 physical cores in one NUMA node.
  Set `OPENREC_STANDALONE_CPUSET=''` before startup to keep Docker placement.
- Cluster startup waits for HiveServer2 to accept connections before running SQL and
  Tez checks. Startup failures now preserve HiveServer2 logs for diagnosis.
- The distribution supplies the monitoring dashboard, scrape jobs, Kafka topics and
  Airflow settings through [platform overlays](https://github.com/open-rec/openrec/tree/v0.2.2/platform).

## Performance and limitations

On the shared benchmark host, valid throughput increased from 265.52 to 419.12 QPS
at 24 Standalone clients and from 129.30 to 265.91 QPS at 16 Cluster clients.
These measurements used development builds and the online path. The Cluster
measurements predate the graph timer fix. They do not predict production capacity.

At 256 Standalone clients one sweep returned 1,071 HTTP 500 responses in 8,000
attempts. Three subsequent runs passed 99% validity. The cause of the burst is
unresolved. The report also records warmup failures and recommendations for sizing.
Use a trusted network for the sample credentials and development ports. Review
access controls, backups and availability before production use.

## Upgrade and rollback

1. Back up configuration, model versions and persistent data. Stop the old deployment
   with its own scripts before changing versions. Preserve named volumes.
2. Use a separate checkout with the [complete manifest](https://github.com/open-rec/openrec/blob/v0.2.2/release/openrec.json).
   Rebuild services and the matching rec-contrib plugin. Custom vector indexes need
   a keyword ID field with doc values. Deploy the matching rank-engine with rec-server.
3. Replace the separate `auto-test` and `model` checkouts with the distribution modules.
   For existing bootstrap build 19, copy only `rank/`, `recall/` and `default.manifest.json`
   to a fresh model root or point `OPENREC_MODEL_ROOT` at a compatible directory.
   Keep the canonical catalog under `openrec/model/feature/catalog`.
4. Use the OpenRec launchers for application-specific infrastructure. Review any custom
   topics, dashboards and scheduler configuration. The HTTP API, Kafka envelope and
   feature catalog 18 remain compatible with v0.2.1.
5. For rollback, stop v0.2.2, restore the [v0.2.1 component set](https://github.com/open-rec/openrec/blob/v0.2.1/release/COMPONENTS.md),
   previous model root and configuration, and rebuild the previous images. Restore the
   backup if data changed. Verify recommendation readiness and active model versions.

[Validation](https://github.com/open-rec/openrec/blob/v0.2.2/release/VALIDATION.md) ·
[Changelog](https://github.com/open-rec/openrec/blob/v0.2.2/CHANGELOG.md)
