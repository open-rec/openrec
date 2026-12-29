# OpenRec Web Demo

A visual demo of open-rec. Browse items across four recall tabs, feed behaviour back through
`rec-client`, and watch the recommendations change on the next load.

It answers what the curl walkthrough cannot: *does user feedback actually move the results, and
which behaviours move them?*

## what you get

- **four tabs** — 猜你喜欢 / 相关推荐 / 热门推荐 / 新品推荐
- **five behaviours** — `click`, `expose`, `buy`, `collect`, `stay`, all pushed to rec-server through the java sdk
- **live counters** for the events recorded against the current user — the history that drives the next recommendation
- **NEW badges** on items that were absent from the previous load of the same tab; this is what the feedback loop looks like
- **a reset button**, without which the demo stops working after a few refreshes (see [repeatability](#repeatability))

## prerequisites

1. Redis and Elasticsearch running, seeded by [init](../init) — the demo uses `user_0` and the `scene_0..2` sample data
2. `rec-server` on port 13579 with representative warmup completed and `/ready` returning HTTP 200
3. JDK 21 and Maven 3.9+, with the matching Java 21 `rec-proto` and `rec-client` installed locally

Full setup: [standalone](../standalone).

For the shortest path, run `../standalone/start.sh` from this directory. It initializes the
whole recommendation chain and starts this demo last on port 12345.

## build and run

```shell
cd openrec/web
# JDK 21 / Spring Boot 4.1.1
mvn clean verify
java -jar target/rec-example-web-0.2.6.jar
```

Open http://localhost:12345

Anything in `src/main/resources/application.properties` can be overridden on the command line:

```shell
java -jar target/rec-example-web-0.2.6.jar \
  --rec.server.endpoint=http://127.0.0.1:13579 \
  --spring.data.redis.host=127.0.0.1 \
  --demo.user-id=user_0 \
  --demo.scene=scene_0
```

## architecture

```
browser ──fetch──> web :12345 ──rec-client sdk──> rec-server :13579 ──> Redis / ES
                      └──────────read──────────> Redis (item details, counters)
```

The backend is not ceremony. Two things require it:

- **the sdk is java** — feeding behaviour back "through the sdk" means a JVM has to make the call
- **rec-server has no CORS** — `WebfluxConfig` registers none, so a browser cannot call port 13579 directly

## Online experiments

**猜你喜欢** follows server assignment by default. Select an active `ab_id` under **AB 实验**
for a read-only view and optionally choose group A or B. **跟随线上** resumes normal assignment.
The backend uses the management token to verify a pinned revision. Selected previews leave
exposure history, user feedback and experimental denominators unchanged.
See the [experiment guide](../docs/online-experiments.md) for the feedback contract.

## where each tab gets its data

| tab | source | exposure filtering |
|---|---|---|
| 猜你喜欢 | `POST /api/recommend` via sdk, no explicit triggers | DAG `filter`; standalone `collector` records exposure |
| 相关推荐 | `POST /api/recommend` via sdk, with `itemIds=[selected]` | DAG `filter`; standalone `collector` records exposure |
| 热门推荐 | rec-server → Elasticsearch `hot` | applied by this module |
| 新品推荐 | rec-server → Elasticsearch `new` | applied by this module |

猜你喜欢 is the DAG's own output, so it is a blend of channels rather than one of them. Each card
carries a `meta` line with the full breakdown behind its score:

```
item_5887   [item_cf_i2i]     recall=item_cf_i2i:0.1700; rank=-
item_7888   [content_i2i +1]  recall=content_i2i:0.0959,hot:0.5833; rank=-
item_6689   [hot]        recall=hot:1.0000; rank=-
```

**An item recalled by several channels lists all of them.** De-duplication retains the first
channel as primary `recallFrom`, while `recallScores` preserves every contribution. Cluster
ranking computes the final score through the configured recall/rank fusion; the primary channel
alone does not determine final order. The badge shows `+n` for additional channels.

Only selected candidates appear in the Web Demo. An absent channel badge does not prove that
recall failed. The startup smoke uses debug `recallDiagnostics` from before filtering, ranking
and truncation, so one overlapping item can demonstrate supply from several recall channels.

`rank=-` means no rank score is available. It can indicate deliberate bypass or fallback after
a ranking failure or timeout; it does not identify the cause on its own. A successful model
score of 0 remains distinct from null. Inspect the request's `graph_trace` and service logs to
distinguish bypass from failures and timeouts. Standalone deliberately bypasses
ranking; starting rank-engine alone does not enable it. Use the complete
[cluster startup](../cluster/README.md) to validate real ranking, displayed as `rank=0.7700`.

Combine de-duplicates channels in configured `recallTypes` order, so the first channel becomes
an item's primary `recallFrom`; every secondary hit remains in `recallScores` / `meta`. The default
operation rule allocates item-CF, content, UserCF, sequence/query embedding, item_search, hot and new candidates using the
ratios in `item_graph.json` and orders the selected items by score. If a channel is short, its quota is
filled by the highest-scoring
unused candidates, so the observed mix can differ from the target rather than returning fewer items.

Fields on each item in the API response:

| field | meaning |
|---|---|
| `score` | final ordering score after configured recall/rank fusion |
| `recallFrom` | first contributing channel; used as the primary operation-rule bucket |
| `recallScore` | score entering the rank stage; null if it never got there |
| `rankScore` | the rank engine's contribution; null on bypass or fallback after a failure/timeout |
| `recallScores` | every channel that recalled it → that channel's score |
| `meta` | the same breakdown as one line, e.g. `recall=content_i2i:0.0959,hot:0.5833; rank=-` |

The last two deliberately do **not** go through `/api/recommend`. The DAG in `item_graph.json` always runs
every channel and merges them in `combine`; nothing in a request selects one. `RecommendReq.type`
exists but no node reads it, so "hot only" is not expressible — asking anyway would return exactly
what 猜你喜欢 returns, under a label that lies.

`RecallTableTask` maps the normalized `new.csv` freshness score into the current Unix-time domain
(`score × one load-time timestamp`). This preserves the source ordering while allowing `NewNode` to
apply its `[now - duration, now]` query. Both `NewNode` and the dedicated tab divide the stored score
by the query-time Unix timestamp before returning it, keeping the displayed business score in the
`0～1` range. The dedicated tab still reads the table directly because a request cannot select only
one DAG channel.

Both tabs display their source in the UI, so nothing personalized-looking is actually a plain table
read.

## which behaviours change recommendations

Three behaviours directly affect recall or filtering in the default item DAG:

| behaviour | trigger | effect on the next recommendation |
|---|---|---|
| `click` | clicking a card | **yes** — the item `TriggerNode` reads recent clicks and uses them as recall triggers |
| `expose` | standalone: returned by server; cluster: actually visible in browser | **yes** — `FilterNode` excludes anything exposed within its window (24h) |
| `dislike` | 不喜欢商品 / 屏蔽类目 / 屏蔽标签 buttons | **yes** — `BlackNode` loads the structured rules and `CombineNode` applies them |
| `stay` | card leaves the viewport, value = dwell seconds | no direct recall/filter effect; cluster feature/history input |
| `buy` | 购买 button | no direct recall/filter effect; cluster feature/history input |
| `collect` | 收藏 button | no direct recall/filter effect; cluster feature/history input |

**Exposure hides the item.** In standalone, `collector.fake-expose.enabled=true`: `CollectorNode`
records DAG results as synthetic exposure, while the Web backend provides the same fallback for 热门
and 新品. In cluster, that property is false and the Web starts with `demo.exposure-mode=viewport`:
an `IntersectionObserver` reports cards after one second at 50% visibility, or on an earlier
visible click. Standalone experiment lists also send these observations for the local report.
This keeps the standalone convenience while making cluster analytics reflect actual displays.

`dislike.value` is structured JSON containing one selected scope: `id`, `category`, or a `tags`
array. It is materialized as prefixed members in Redis. The ordinary event index is
`event:{userId}:{scene}:{type}` → sorted set of `(itemId, timestamp)`; this index does not retain
`stay.value` (dwell seconds). In standalone, the direct Redis push path therefore drops that value.
In cluster, the Kafka mutation retains the event payload for data-processor's feature and history
projections, including numeric event values.

The item `TriggerNode` consumes click, `FilterNode` consumes expose, and `BlackNode` consumes dislike.
`buy`, `collect`, and `stay` do not directly change those recall/filter rules. In cluster their effect
on ranking depends on the active feature/model configuration; they are not universally inert.

## seeing the feedback loop

1. open 猜你喜欢, note the ids
2. click 3–5 cards (each bumps the `click` counter)
3. press **重新加载**
4. anything carrying a **NEW** badge was not in the previous result set

Underneath: the clicks became members of `event:{user_0}:scene_0:click`; the next request's
`user_trigger` reads them as triggers; `item_cf_i2i` and `item_seq_emb` recall neighbours of those items
instead of the previous ones.

Cross-check from outside the browser:

```shell
redis-cli ZRANGE 'event:{user_0}:scene_0:click' 0 -1 WITHSCORES
```

and in the rec-server log, `user_trigger with trigger size:N` grows as you click.

Measured on the sample dataset, starting from a cold `user_0` (no clicks):

| state | trigger size | item_cf_i2i size | top of 猜你喜欢 |
|---|---|---|---|
| no clicks | 0 | 0 | `item_6689 item_5609 item_5248 …` — all from the hot table |
| after one click on `item_2` | 1 | 26 | `item_5887 item_3209 item_7151 item_5862 item_455 item_1218 …` |

Those six match the item-CF candidates for `scene_0` / `item_2`, so the click propagated all the way from
the sdk into the recall result.

**Pick a well-connected item to see this clearly.** The effect is only visible when the clicked item
has neighbours in the `item_cf_i2i` table. Clicking something absent from it (`item_100`, for instance) still
raises `trigger size`, but `item_cf_i2i size` stays 0 and the page changes only through the exposure filter.
Check first:

```shell
curl -ksS -u elastic:openrec-es-password \
  -H 'Content-Type: application/json' \
  'https://localhost:9200/openrec-recall-item-cf-i2i-active/_count' \
  --data '{"query":{"bool":{"filter":[{"term":{"scene":"scene_0"}},{"term":{"left_item":"item_2"}}]}}}'
```

## repeatability

In standalone, business recommendations make `CollectorNode` write synthetic exposure records;
in cluster, the browser reports visible cards. Readiness probes do not write synthetic exposures.
`FilterNode` excludes recent exposures in both modes, so repeated browsing can exhaust a small
fixture's candidate pool and leave 猜你喜欢 empty.

**重置曝光** deletes `event:{userId}:{scene}:expose` and the pool comes back. It writes to Redis
directly to clear the whole serving-state key. Standalone event `DELETE` can remove specified
item members through the SDK, but cannot express this whole-key reset; cluster rejects public
event `DELETE`. Resetting these Redis keys does not erase Kafka/Hive history or retract
data-processor feature aggregates. Prefixed dislike rules are cleared by the dedicated dislike
reset endpoint, not by treating them as ordinary item IDs.

## api

| method | path | purpose |
|---|---|---|
| GET | `/api/config` | page defaults: user, scene list, page size, which behaviours matter |
| GET | `/api/tab/{guess\|related\|hot\|new}` | items for a tab; `?scene=&userId=&size=&itemId=` |
| POST | `/api/feedback` | report one behaviour: `{userId, itemId, scene, type, value}` |
| POST | `/api/feedback/batch` | report visible items together: `{userId, itemIds, scene, type}` |
| GET | `/api/state` | event counters for a user and scene |
| POST | `/api/reset` | clear exposures; `{"clearClicks": true}` also clears clicks |
| POST | `/api/reset/dislike` | clear the current user's dislike rules for one scene |

Usable without a browser:

```shell
curl 'http://localhost:12345/api/tab/guess?scene=scene_0&userId=user_0&size=5'

curl -X POST http://localhost:12345/api/feedback \
  -H 'Content-Type: application/json' \
  -d '{"userId":"user_0","itemId":"item_42","scene":"scene_0","type":"click"}'

curl 'http://localhost:12345/api/state?userId=user_0&scene=scene_0'
```

## notes

**Quoted ids.** Recall tables were written with `GenericJackson2JsonRedisSerializer`, so a sorted-set
member is literally `"item_1069"` — quotes included. rec-server's multi-key
`RedisService.getZSet(List, ...)` does not strip them either, so IDs from `item_cf_i2i` arrive
quoted too (the single-key overload does strip them). `support/Ids.unquote` handles both; without it
`item:{"item_1069"}` misses in Redis and cards render blank.

**Cold start on 相关推荐.** The first `item_seq_emb` request after a restart may pay for the
Elasticsearch TLS handshake. The packaged `item_graph.json` currently allows 300 ms; increase that
node timeout in a published Serving Graph version if the deployment's measured cold latency is
higher.

**新品推荐 ordering.** The sample dataset's normalized freshness score is rebased at initialization
time. It demonstrates the online time-window query but does not claim the synthetic items were
actually published today.
