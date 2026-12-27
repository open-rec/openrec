# OpenRec v0.2.3-dev components

The [distribution manifest](openrec.json) fixes all seven source revisions.
Use `./scripts/release/checkout-components.sh` from the distribution directory
to reproduce this set. This development snapshot includes replay-aware serving and deterministic training.
The Go client also uses the nested module tag `go-client/v0.2.2`.

| Repository | Commit |
|---|---|
| [bigdata-platform](https://github.com/open-rec/bigdata-platform/tree/a29a7d090824f0fb886c556a0a9a87e6263f0a7a) | `a29a7d090824f0fb886c556a0a9a87e6263f0a7a` |
| [data-processor](https://github.com/open-rec/data-processor/tree/76a587247ba2a5f537a25b67a6f30cdcb632171a) | `76a587247ba2a5f537a25b67a6f30cdcb632171a` |
| [rank-engine](https://github.com/open-rec/rank-engine/tree/cafb6218fc1e98057bcf6897985cd51e7ffd7e3f) | `cafb6218fc1e98057bcf6897985cd51e7ffd7e3f` |
| [rec-algorithm](https://github.com/open-rec/rec-algorithm/tree/c8e317a350e56402891de155770b3731c0f3a85e) | `c8e317a350e56402891de155770b3731c0f3a85e` |
| [rec-console](https://github.com/open-rec/rec-console/tree/b3d7bf392289625361d5752c3b964fc3e955243a) | `b3d7bf392289625361d5752c3b964fc3e955243a` |
| [rec-server](https://github.com/open-rec/rec-server/tree/eaf17af999c695b0ff0d7182cddd26e1a87b8b1a) | `eaf17af999c695b0ff0d7182cddd26e1a87b8b1a` |
| [sdk](https://github.com/open-rec/sdk/tree/c36c47aeb9f1dbc3d01db538bb1a6a89d3da4bb0) | `c36c47aeb9f1dbc3d01db538bb1a6a89d3da4bb0` |

The SDK and data-processor build against the rec-server protocol at the listed commit.
Rank-engine tests use the listed rec-algorithm. The algorithm test fixture is pinned
to the same CSV content as v0.2.2.

The [model module](../model), [autotest](../autotest) and [evaluation](../evaluation) ship inside OpenRec.
The separate CPU model ZIP contains bootstrap build 20 using catalog 18.
Custom model roots remain supported. OpenRec supplies the application-specific
[platform configuration](../platform) to bigdata-platform.

See the v0.2.2 [release notes](../RELEASE_NOTES.md), [validation](VALIDATION.md) and
[component set](https://github.com/open-rec/openrec/blob/v0.2.2/release/COMPONENTS.md).
