# Explore recommendations

Start the [Web Demo](../README.md) and open **猜你喜欢**. The default identity is
`user_0` in `scene_0`. On a phone choose **设置** to change the identity or try an
experiment. Changes take effect when you select an option or finish editing a user ID.

## Compare lists

| View | Candidate source | Filtering |
|---|---|---|
| 猜你喜欢 | Item DAG using the user's recent clicks | DAG filters |
| 相关推荐 | Item DAG with the opened item as an explicit trigger | DAG filters |
| 热门推荐 | Active Elasticsearch `hot` table via rec-server | Web checks recent exposures |
| 新品推荐 | Active Elasticsearch `new` table via rec-server | Web checks recent exposures |

Click several items, return to the list, then press **重新加载**. **新出现** marks items
absent from the previous load of this tab. A click changes the available triggers. An
item without neighbours may make little difference. Exposure filtering can also change
the results. Use [evaluation](../../evaluation/) for measured quality comparisons.

**推荐解释** shows every channel in `recallScores`, including channels added to a
Runtime in the console. The badge shows the primary channel and counts additional hits.
An absent channel may have supplied candidates that did not survive filtering or
truncation. Inspect `recallDiagnostics` in a [debug request](../../docs/first-request.md)
to check supply. A missing ranking score is shown as **—**. Standalone skips ranking by
default. In Cluster, use the request trace and rank-engine logs to check for timeouts or
errors. A model score of zero is displayed as **0.0000**.

## Feedback

The green dots mark events that directly affect the default item DAG. The counters
reflect the current Redis state. Cluster projections can lag behind a successful write.

| Event | What happens |
|---|---|
| `click` | Opening a card supplies a trigger for later requests. |
| `expose` | The filter excludes recently exposed items. |
| `dislike` | Block an item, category or tags from the feedback menu. |
| `stay` | Leaving a visible card records whole seconds of dwell time. |
| `collect`, `buy` | The star and bag record events for the user. |

Standalone records synthetic exposures for ordinary returned lists. Cluster uses browser
visibility. Standalone experiment lists also send visibility events for attribution.
A card must be at least 50% visible for one continuous second or clicked while at least
half visible. Returning from details retains the original list's exposure flags.

Use **行为** on a phone to inspect counters and reset filters. **重置曝光** and
**重置负反馈** clear the corresponding Redis keys for this user and scene and refresh
the list. Kafka and Hive history and previously computed feature aggregates are retained.

## Try an experiment

**跟随线上** uses the live assignment. Each active experiment is listed once by
`ab_id`. Select one for a read-only preview, optionally choosing A or B. Feedback,
exposure reports and resets are disabled in preview. If the pinned revision expires,
choose another experiment or explicitly return to **跟随线上**. Hot and new are
independent table views and remain outside A/B routing.

See [online experiments](../../docs/online-experiments.md) for routing and attribution.
