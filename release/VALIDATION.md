# OpenRec v0.2.6 validation

## Application availability

The [acceptance report](../docs/reliability-acceptance.md) records Standalone
container recreation, Cluster replica failover, concurrent publications, model
synchronization and delivery recovery. The isolated deployment used the sample
fixture on one Docker host. It did not exercise infrastructure failover.

- Eight races each produced one accepted publication and one conflict.
- After a JVM crash during a Kafka outage, 48 queued experiment records
  survived. Spark attributed 24 distinct clicked cards and rejected an
  unrelated request. The A/A check passed three times after waiting for the
  full plan generation to synchronize.
- Two five-minute windows included 346,073 complete recommendation responses
  and 599 accepted clicks. Each click ID appeared once in history.
- [Version comparison](../benchmark/results/v0.2.6-dev/README.md) covers
  57,600 requests across the two deployment modes and both versions. At
  32 clients median valid throughput changed by −3.04% in Standalone and
  +0.38% in Cluster. These measurements used development builds and shared
  host resources. They establish neither uninterrupted service nor a production
  capacity guarantee.

## Reproduce

Follow the [autotest instructions](../autotest/README.md#reliability) for the
required images, fixtures and dependencies. Run from the distribution root.

```bash
./scripts/ci/validate.sh
./scripts/ci/build-components.sh
OPENREC_RELIABILITY_DATA=1 python3 autotest/run.py cluster --suite reliability
```

Use a disposable full Cluster for the separate
[attribution test](../autotest/README.md#cluster-attribution). The release
candidate retains the same ranking, recall and feedback contracts and adds
metadata, application readiness and replay checks.

## Release checks

Check the tagged revision in [GitHub Actions](https://github.com/open-rec/openrec/actions)
for Quality, Standalone E2E and Cluster E2E. The release job verifies both
organization profiles, the architecture diagrams, component ancestry and the
experiment compatibility lock. It builds and validates the source archive
and the optional CPU model bundle before publication.
