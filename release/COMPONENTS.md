# OpenRec v0.2.8 components

The [distribution manifest](openrec.json) pins all seven components. Run
`./scripts/release/checkout-components.sh` from the distribution root to
check out the exact revisions. The Go module tag is `go-client/v0.2.7`.

| Repository | Version | Commit |
|---|---|---|
| [bigdata-platform](https://github.com/open-rec/bigdata-platform/tree/2188bfff66981dedd2670b4aeb9545ddef9ebeb8) | v0.2.8 | `2188bfff66981dedd2670b4aeb9545ddef9ebeb8` |
| [data-processor](https://github.com/open-rec/data-processor/tree/d87eb0df26c3eda95bf14bb3286dcef3d40017fc) | v0.2.7 | `d87eb0df26c3eda95bf14bb3286dcef3d40017fc` |
| [rank-engine](https://github.com/open-rec/rank-engine/tree/c1a71d3da18c5232e4132eccc953e5b4a458f493) | v0.2.8 | `c1a71d3da18c5232e4132eccc953e5b4a458f493` |
| [rec-algorithm](https://github.com/open-rec/rec-algorithm/tree/3b09837726209e5da4a85f49f4637189823b569e) | v0.2.8 | `3b09837726209e5da4a85f49f4637189823b569e` |
| [rec-console](https://github.com/open-rec/rec-console/tree/828bdacd7c57b5d67f390127e1d0a75c4a7211fc) | v0.2.8 | `828bdacd7c57b5d67f390127e1d0a75c4a7211fc` |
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
