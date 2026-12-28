# Try the movie demo

[OpenRec](../README.md)

Start with the [quick start](../README.md#quick-start). Use a fresh directory on a Linux host. If several JDKs are installed, point `OPENREC_JAVA21_HOME` or `JAVA_HOME` at JDK 21.

The checkout script places seven components next to the distribution at the exact revisions in
[the release manifest](../release/openrec.json).
The first start builds the services, imports 10,000 users, 10,000 items and 143,488 events,
then verifies a recommendation before opening the demo port. Run the remaining commands
from `openrec-workspace/openrec`.

1. Open the [Web Demo](http://127.0.0.1:12345), select a user and click a movie.
   Refresh the list to see recommendations after that feedback.
2. Open the [console](http://127.0.0.1:8095) to inspect the serving graph, from retrieval
   through filters and merging. Use [Grafana](http://127.0.0.1:3000) to inspect traffic.
3. If startup stalls, check [readiness](http://127.0.0.1:13579/ready) and the
   [warmup guide](recommendation-readiness.md).

![OpenRec movie recommendations in the Web Demo](https://raw.githubusercontent.com/open-rec/.github/master/profile/images/rec_web_demo.png)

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

Run `./standalone/stop.sh` to stop the applications. Use `./standalone/stop.sh --with-storage`
to stop the infrastructure too. Both commands preserve the data volumes. See the
[standalone guide](../standalone) for manual setup and diagnostics.

Keep the sample credentials and ports on an isolated development network. The cluster
Compose setup is an integration environment. Review access controls, secrets and high
availability before deploying it to production.
