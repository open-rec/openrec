# OpenRec v0.2.6 components

The [distribution manifest](openrec.json) pins all seven source revisions.
Run `./scripts/release/checkout-components.sh` in the distribution checkout
to reproduce this set. The unchanged algorithm stays at v0.2.5. The Go
module tag is `go-client/v0.2.6`.

| Repository | Version | Commit |
|---|---|---|
| [bigdata-platform](https://github.com/open-rec/bigdata-platform/tree/9f0161e7b33078275ba8b5c59b3a366b5b23bcd6) | v0.2.6 | `9f0161e7b33078275ba8b5c59b3a366b5b23bcd6` |
| [data-processor](https://github.com/open-rec/data-processor/tree/741c6db27c55c5d7ef4c3edd68182066e72adc90) | v0.2.6 | `741c6db27c55c5d7ef4c3edd68182066e72adc90` |
| [rank-engine](https://github.com/open-rec/rank-engine/tree/d730e0bbaa8de8a9a5e76f56d48d97b37e75b715) | v0.2.6 | `d730e0bbaa8de8a9a5e76f56d48d97b37e75b715` |
| [rec-algorithm](https://github.com/open-rec/rec-algorithm/tree/0b09bb1e2824869a213e1e030c699fe279580b85) | v0.2.5 | `0b09bb1e2824869a213e1e030c699fe279580b85` |
| [rec-console](https://github.com/open-rec/rec-console/tree/03af788ae7d880d97679678f002fb3d6becb51ce) | v0.2.6 | `03af788ae7d880d97679678f002fb3d6becb51ce` |
| [rec-server](https://github.com/open-rec/rec-server/tree/461dd5c8f7f68d6ede362866af856c2820b731e8) | v0.2.6 | `461dd5c8f7f68d6ede362866af856c2820b731e8` |
| [sdk](https://github.com/open-rec/sdk/tree/9e177c0c6068ed99b99e879f65b583f97620756d) | v0.2.6 | `9e177c0c6068ed99b99e879f65b583f97620756d` |

Build rec-server before the Java SDK and data-processor. Both workflows
use the rec-server revision above. Rank-engine uses the pinned algorithm
with feature catalog 19 and bootstrap build 21. The recommendation API
and Kafka envelope retain their previous versions.

See the [upgrade and rollback instructions](../RELEASE_NOTES.md#upgrade-and-rollback)
before migrating metadata, runtime snapshots and model storage.
