# OpenRec v0.2.3-dev components

The [distribution manifest](openrec.json) fixes all seven source revisions.
Use `./scripts/release/checkout-components.sh` from the distribution directory
to reproduce this set. This development snapshot includes replay-aware serving and deterministic training.
The Go client also uses the nested module tag `go-client/v0.2.2`.

| Repository | Commit |
|---|---|
| [bigdata-platform](https://github.com/open-rec/bigdata-platform/tree/a29a7d090824f0fb886c556a0a9a87e6263f0a7a) | `a29a7d090824f0fb886c556a0a9a87e6263f0a7a` |
| [data-processor](https://github.com/open-rec/data-processor/tree/76a587247ba2a5f537a25b67a6f30cdcb632171a) | `76a587247ba2a5f537a25b67a6f30cdcb632171a` |
| [rank-engine](https://github.com/open-rec/rank-engine/tree/6f2498e7ab4025b7b63c4954cca703b968ac0ce6) | `6f2498e7ab4025b7b63c4954cca703b968ac0ce6` |
| [rec-algorithm](https://github.com/open-rec/rec-algorithm/tree/1435733db6bc577bb75bf77dd72109ad8ccf1e72) | `1435733db6bc577bb75bf77dd72109ad8ccf1e72` |
| [rec-console](https://github.com/open-rec/rec-console/tree/659ac04be6d90f24f3ca2fdcabd2835967e13310) | `659ac04be6d90f24f3ca2fdcabd2835967e13310` |
| [rec-server](https://github.com/open-rec/rec-server/tree/c20cd9378481e0f2a5ea0f572206111e1a2e651e) | `c20cd9378481e0f2a5ea0f572206111e1a2e651e` |
| [sdk](https://github.com/open-rec/sdk/tree/c36c47aeb9f1dbc3d01db538bb1a6a89d3da4bb0) | `c36c47aeb9f1dbc3d01db538bb1a6a89d3da4bb0` |

The SDK and data-processor build against the rec-server protocol at the listed commit.
Rank-engine tests use the listed rec-algorithm. The algorithm test fixture is pinned
to the same CSV content as v0.2.2.

The [model module](../model), [autotest](../autotest) and [evaluation](../evaluation) ship inside OpenRec.
The separate CPU model ZIP contains bootstrap build 19 using catalog 18.
Custom model roots remain supported. OpenRec supplies the application-specific
[platform configuration](../platform) to bigdata-platform.

See the v0.2.2 [release notes](../RELEASE_NOTES.md), [validation](VALIDATION.md) and
[component set](https://github.com/open-rec/openrec/blob/v0.2.2/release/COMPONENTS.md).
