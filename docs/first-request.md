# Try the recommendation demo

[OpenRec](../README.md)

Follow the [quick start](../README.md#quick-start) in an empty directory.
Stay in the extracted `openrec-workspace-0.2.8` directory. The launcher fetches
missing images, imports 10,000 users, 10,000 items and 143,488 events, and verifies
a recommendation before opening the demo port. For a source checkout, follow
the [deployment guide](deployment.md).

1. Open the [Web Demo](http://127.0.0.1:12345), choose a user and open an item.
   On a phone use **Settings** to change the user and **Activity** to check feedback.
   Return to the list and press **Refresh** to see a new recommendation.
   Open **Why this item?** to inspect the [contributing channels](../web/docs/usage.md).
2. Open the [console](http://127.0.0.1:8095) to inspect the serving graph, from retrieval
   through filters and merging. Use [Grafana](http://127.0.0.1:3000) to inspect traffic.
3. If startup stalls, check [readiness](http://127.0.0.1:13579/ready) and the
   [warmup guide](recommendation-readiness.md).

[Desktop view](https://github.com/open-rec/.github/blob/master/profile/images/demo_en.png) · [Phone view](https://github.com/open-rec/.github/blob/master/profile/images/mobile_en.png)

## Send a recommendation request

```bash
curl -fsS -X POST http://127.0.0.1:13579/api/recommend/item \
  -H 'Content-Type: application/json' -d '{
  "requestId": "standalone-1",
  "body": {
    "scene": "scene_0",
    "size": 10,
    "userId": "user_247",
    "deviceId": "device-1",
    "type": "click",
    "debug": true
  }
}'
```

Read `data.results` for the items the user will see. With `debug` enabled,
`data.recallDiagnostics` shows the candidate count and status of each retrieval node
**before** filtering and merging. A node can supply candidates even when none make the
final list. Standalone skips model scoring by default.

[HTTP API](https://github.com/open-rec/rec-server#api) · [Java, Go and Python clients](https://github.com/open-rec/sdk#api-mapping) · [Local Swagger UI](http://127.0.0.1:13579/swagger-ui/index.html)

## Stop the demo

Run `./stop.sh standalone` to stop the applications. Use `./stop.sh standalone --with-storage`
to stop the infrastructure too. Both commands preserve the data volumes. See the
[standalone guide](../deploy/standalone) for manual setup and diagnostics.

Keep the sample credentials and ports on an isolated development network. The cluster
Compose setup is an integration environment. Review access controls, secrets and high
availability before deploying it to production.
