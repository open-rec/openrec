# OpenRec v0.2.7 components

The [distribution manifest](openrec.json) pins all seven components. Run
`./scripts/release/checkout-components.sh` from the distribution root to
check out the exact revisions. The Go module tag is `go-client/v0.2.7`.

| Repository | Version | Commit |
|---|---|---|
| [bigdata-platform](https://github.com/open-rec/bigdata-platform/tree/d8eff3f343585a0fa1aac1d50f07d1bbc4415b1a) | v0.2.7 | `d8eff3f343585a0fa1aac1d50f07d1bbc4415b1a` |
| [data-processor](https://github.com/open-rec/data-processor/tree/d87eb0df26c3eda95bf14bb3286dcef3d40017fc) | v0.2.7 | `d87eb0df26c3eda95bf14bb3286dcef3d40017fc` |
| [rank-engine](https://github.com/open-rec/rank-engine/tree/60c190ef47ad11b84831105c956c7c9233976e4f) | v0.2.7 | `60c190ef47ad11b84831105c956c7c9233976e4f` |
| [rec-algorithm](https://github.com/open-rec/rec-algorithm/tree/b9159fc58de4bd0821517c7f68d49c518c3b6993) | v0.2.7 | `b9159fc58de4bd0821517c7f68d49c518c3b6993` |
| [rec-console](https://github.com/open-rec/rec-console/tree/b00e7aeafb0aaefb95e5f4c19d32f4433070d2eb) | v0.2.7 | `b00e7aeafb0aaefb95e5f4c19d32f4433070d2eb` |
| [rec-server](https://github.com/open-rec/rec-server/tree/ba4bed770a5f28f7cf57aa77c02668506dcc6329) | v0.2.7 | `ba4bed770a5f28f7cf57aa77c02668506dcc6329` |
| [sdk](https://github.com/open-rec/sdk/tree/3ca4c9188cccbf6c014e934a3824405fdbce3322) | v0.2.7 | `3ca4c9188cccbf6c014e934a3824405fdbce3322` |

Build rec-server before the Java SDK and data-processor. Their workflows use
the same rec-proto revision. Rank-engine installs the pinned rec-algorithm
with feature catalog 19 and bootstrap build 21. The recommendation API and
Kafka mutation envelope remain at version 1.

The [experiment lock](https://github.com/open-rec/experiments/blob/release/0.2.7/openrec_experiments/compatibility.json)
records the corresponding distribution and algorithm commits. The organization
profile and research code are separate from the installation.

Review the [upgrade and rollback instructions](../RELEASE_NOTES.md#upgrade-and-rollback)
before changing runtime metadata or model storage.
