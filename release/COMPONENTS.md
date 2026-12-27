# OpenRec components

For v0.2.2 development, [openrec.json](openrec.json) pins the seven source repositories.
The [model module](../model) ships with OpenRec. Startup can build the default artifacts
from the sample data, and releases can include a prebuilt bundle.

## v0.2.1

Each commit below corresponds to the component’s annotated `v0.2.1` tag.

| Repository | Commit |
|---|---|
| bigdata-platform | `c53c09e8cd4c989c9906308eeac89f1105a9a248` |
| data-processor | `9375807ee022152aa44c1335bb26a23269984414` |
| rank-engine | `64b9bde6ed3456c526bf3997fe2958aa75e62a30` |
| rec-algorithm | `eb4e462ab5d1a5d78a338900878ad5799b263afd` |
| rec-console | `3ed8c429fd7e1323b8cd68d1074eacceceb351a0` |
| rec-server | `d61cd31f964cd31b1644343b435a7bfd7fa6c2f6` |
| sdk | `fe0414865c73fcedc7a83585cb8ea4550eee1bff` |
| model | `83409f8914865bb8224994abbd1947a69137fe5d` |

In v0.2.1 the separate model repository provided an optional bootstrap bundle.
Build 19, feature catalog 18 and the versioned Kafka envelope remain compatible.

The SDK and data-processor workflows use rec-server's exact protocol commit.
Rank-engine tests use the pinned rec-algorithm. The SDK Go module tag is `go-client/v0.2.1`.
See [release notes](../RELEASE_NOTES.md) and [validation](VALIDATION.md).
