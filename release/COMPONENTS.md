# OpenRec v0.2.1 candidate components

All repositories are on the local `release/0.2.1` branch. These commits must be available
on the component remotes before running hosted builds or publishing the distribution.

| Repository | Commit |
|---|---|
| bigdata-platform | `11d365a6665bdf3d4237e80eeeb66f0fd4ef2fda` |
| data-processor | `6d54e60f36bc9450385949b39e466ba4b771cb33` |
| rank-engine | `4ab78b3417d9f3468b6f1bc0304ef81c7b902084` |
| rec-algorithm | `1c224ec7efc47cbe53ce1a3a12d3ce0c33cc1bde` |
| rec-console | `ce03d3c0c5053f5149ca25bb61cb338bdbdbe37d` |
| rec-server | `e267ba1f4e7912298944d8cfd0aae869a93fca98` |
| sdk | `aa67fc06d43d9febb83faccce2b06cc9c224682f` |
| model | `74a26a0c6bc5b236ed7540debe4d539845b4fd43` |

[openrec.json](openrec.json) pins the seven source-build dependencies. The model
repository is a separate optional bootstrap bundle. Fresh installations can build
CPU artifacts from the committed fixture. Build 19, feature catalog 18 and the
versioned Kafka envelope remain compatible.

Publish rec-server and rec-algorithm before dependent component CI. The SDK and
data-processor workflows use rec-server's exact protocol commit. Rank-engine tests
use the pinned rec-algorithm. The planned SDK Go module tag is `go-client/v0.2.1`.
See [release notes](../RELEASE_NOTES.md) and [validation](VALIDATION.md).
