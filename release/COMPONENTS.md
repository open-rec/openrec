# OpenRec v0.2.5 components

The [distribution manifest](openrec.json) pins all seven source revisions.
Run `./scripts/release/checkout-components.sh` from the distribution directory
to reproduce this set. Each component uses v0.2.5. The Go module also uses
`go-client/v0.2.5`.

| Repository | Commit |
|---|---|
| [bigdata-platform](https://github.com/open-rec/bigdata-platform/tree/cf4e5bb445119e3c7d120337edc4762ab0ab485f) | `cf4e5bb445119e3c7d120337edc4762ab0ab485f` |
| [data-processor](https://github.com/open-rec/data-processor/tree/41731fc51749fe13d86a8f8deadb906f23b0ce84) | `41731fc51749fe13d86a8f8deadb906f23b0ce84` |
| [rank-engine](https://github.com/open-rec/rank-engine/tree/ed0cc501c31002a88e86901dc205b3404c887d12) | `ed0cc501c31002a88e86901dc205b3404c887d12` |
| [rec-algorithm](https://github.com/open-rec/rec-algorithm/tree/0b09bb1e2824869a213e1e030c699fe279580b85) | `0b09bb1e2824869a213e1e030c699fe279580b85` |
| [rec-console](https://github.com/open-rec/rec-console/tree/4f8b394aacf6e2a35c397a549d2dfd62c2eb7cf9) | `4f8b394aacf6e2a35c397a549d2dfd62c2eb7cf9` |
| [rec-server](https://github.com/open-rec/rec-server/tree/ef871bcbb0fdb2f62d9cf881b99e4687575a7e4a) | `ef871bcbb0fdb2f62d9cf881b99e4687575a7e4a` |
| [sdk](https://github.com/open-rec/sdk/tree/91a5b06295833ecbf9e4a80eed37627a8e2eee0b) | `91a5b06295833ecbf9e4a80eed37627a8e2eee0b` |

Build rec-server before the Java SDK and data-processor. Build rec-algorithm
before testing rank-engine. Their CI workflows use the corresponding commits
above. The algorithm CI fixture uses the same input CSVs as v0.2.2.
Use catalog 19 and bootstrap build 21 together.

See the [upgrade and rollback instructions](../RELEASE_NOTES.md#upgrade-and-rollback)
before migrating existing graphs, feature spaces and streaming checkpoints.
