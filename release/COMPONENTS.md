# OpenRec v0.2.4 components

The [distribution manifest](openrec.json) pins all seven source revisions.
Run `./scripts/release/checkout-components.sh` from the distribution directory
to reproduce this set. The platform keeps its tested v0.2.2 revision.
The console uses v0.2.4. The other five components stay at v0.2.3.
The Go module also uses
`go-client/v0.2.3`.

| Repository | Commit |
|---|---|
| [bigdata-platform](https://github.com/open-rec/bigdata-platform/tree/a29a7d090824f0fb886c556a0a9a87e6263f0a7a) | `a29a7d090824f0fb886c556a0a9a87e6263f0a7a` |
| [data-processor](https://github.com/open-rec/data-processor/tree/40ae0212edec7e9ab949f931db28d704a874a927) | `40ae0212edec7e9ab949f931db28d704a874a927` |
| [rank-engine](https://github.com/open-rec/rank-engine/tree/78bef295670171c94187117aec931a0338ad401e) | `78bef295670171c94187117aec931a0338ad401e` |
| [rec-algorithm](https://github.com/open-rec/rec-algorithm/tree/b54a5803007c94acbf6166b4d63a9d069f34a1f0) | `b54a5803007c94acbf6166b4d63a9d069f34a1f0` |
| [rec-console](https://github.com/open-rec/rec-console/tree/56755ac6abddbf9886a749c086554a715285e4da) | `56755ac6abddbf9886a749c086554a715285e4da` |
| [rec-server](https://github.com/open-rec/rec-server/tree/8cc1d0569e3eb758af974891974b247ebf3133b6) | `8cc1d0569e3eb758af974891974b247ebf3133b6` |
| [sdk](https://github.com/open-rec/sdk/tree/61d3fbf486e5dea4e620dfef90f9621a7fbc8aea) | `61d3fbf486e5dea4e620dfef90f9621a7fbc8aea` |

Build rec-server before the Java SDK and data-processor. Build rec-algorithm
before testing rank-engine. Their CI workflows use the corresponding commits
above. The algorithm CI fixture uses the same input CSVs as v0.2.2.
Use catalog 19 and bootstrap build 21 together.

See the [upgrade and rollback instructions](../RELEASE_NOTES.md#upgrade-and-rollback)
before migrating existing graphs, feature spaces and streaming checkpoints.
