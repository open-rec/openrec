# OpenRec v0.2.1 candidate components

All repositories are on the local `release/0.2.1` branch. These commits must be available
on the component remotes before running hosted builds or publishing the distribution.

| Repository | Commit |
|---|---|
| bigdata-platform | `11d365a6665bdf3d4237e80eeeb66f0fd4ef2fda` |
| data-processor | `3a05e36f921dde66d83d84b1f6f87328cb61197c` |
| rank-engine | `f9d07ac64943d4380e73041a19151b14015cc11f` |
| rec-algorithm | `136455e622b2e15cd502efaa851188f5bd8ac399` |
| rec-console | `ce03d3c0c5053f5149ca25bb61cb338bdbdbe37d` |
| rec-server | `a8889a6670212302c1b6120c43b5093901607724` |
| sdk | `0b5580d09e8c953f8a62abf21729da1dda461714` |
| model | `74a26a0c6bc5b236ed7540debe4d539845b4fd43` |

[openrec.json](openrec.json) pins the seven source-build dependencies. The model
repository is a separate optional bootstrap bundle. Fresh installations can build
CPU artifacts from the committed fixture. Build 19, feature catalog 18 and the
versioned Kafka envelope remain compatible.

Publish rec-server and rec-algorithm before dependent component CI. The SDK and
data-processor workflows use rec-server's exact protocol commit. Rank-engine tests
use the pinned rec-algorithm. The planned SDK Go module tag is `go-client/v0.2.1`.
See [release notes](../RELEASE_NOTES.md) and [validation](VALIDATION.md).
