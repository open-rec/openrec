# Web Demo implementation and API

## Build and run independently

Use JDK 21 and Maven 3.9+ with matching `rec-proto` and `rec-client` installed locally.
Start Redis and Elasticsearch with [sample data](../../init/). Confirm rec-server
[readiness](../../docs/recommendation-readiness.md) on port 13579.
Run these commands from the Web module.

```bash
mvn clean verify
java -jar target/rec-example-web-*.jar \
  --rec.server.endpoint=http://127.0.0.1:13579 \
  --spring.data.redis.host=127.0.0.1 \
  --demo.user-id=user_0 --demo.scene=scene_0
```

[Application properties](../src/main/resources/application.properties) set the defaults.
Use the same private `SERVING_GRAPH_TOKEN` as rec-server. The backend keeps the token,
reads item details and counters from Redis, and calls rec-server for serving, active
recall tables and experiment previews. Cluster startup selects `demo.exposure-mode=viewport`.

The [static resources](../src/main/resources/static/) are packaged with Spring Boot.
Native ES modules need no Node build. `js/app.js` binds controls, `js/api.js` handles HTTP,
`js/features/` owns list navigation, experiment selection and feedback, and
`js/components/` renders cards and dialogs. Desktop and touch layouts share one control
tree and one set of event handlers. Run the [browser tests](../../autotest/) against a
disposable deployment.

## Same-origin API

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/config` | Defaults, scenes, page size and exposure mode |
| GET | `/api/experiments` | Live experiment directory under `activeExperiments` |
| GET | `/api/tab/{guess\|related\|hot\|new}` | List by `scene`, `userId` and `size`. Related also takes `itemId`. |
| GET | `/api/state` | Event counters by user and scene |
| POST | `/api/feedback` | Single event with `userId`, `itemId`, `scene`, `type`, optional `value` and `attribution` |
| POST | `/api/feedback/batch` | Parallel `itemIds` and optional `attributions` for visible items |
| POST | `/api/reset` | Clear exposures by user and scene. Set `clearClicks` to clear clicks too. |
| POST | `/api/reset/dislike` | Clear dislike rules by user and scene |

```bash
curl 'http://localhost:12345/api/tab/guess?scene=scene_0&userId=user_0&size=5'
curl -X POST http://localhost:12345/api/feedback \
  -H 'Content-Type: application/json' \
  -d '{"userId":"user_0","itemId":"item_42","scene":"scene_0","type":"click"}'
curl 'http://localhost:12345/api/state?userId=user_0&scene=scene_0'
```

A DAG response can include `context` with the runtime, graph version, request ID and
trace ID. Feedback uses the original list identity, position and trace. Retrying a
transport failure reuses the logical event ID and time when attribution is present.
For a read-only guess preview send `ab_id`, `revision` and optionally `group_id` together.
See the [attribution contract](../../docs/online-experiments.md).

The item fields `recallFrom` and `recallScores` describe the primary channel and all
contributions. `recallScore` and `rankScore` are optional stage scores. `score` is the
final score. The fixture rebases freshness at import time so the new-item time window
works with historical data.

A dislike value is a JSON string containing an `id`, a `category` or a `tags` array.
Other event indexes use the sorted set `event:{userId}:{scene}:{type}`. Its members
retain item IDs and timestamps. Cluster also sends event values such as dwell seconds
through Kafka to feature and history projections.
