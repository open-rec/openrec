from openrec_test.lifecycle import cleanup_guard
import copy
import re
import time

import pytest

from openrec_test.client import business, eventually


def test_health_and_contracts(clients, mode):
    assert clients["server"].request("/ready")["ready"] is True
    business(clients["server"].request("/health"))
    assert "/api/recommend/item" in clients["server"].request("/v3/api-docs")["paths"]
    assert "/api/serving-graph" in clients["console"].request("/openapi.json")["paths"]
    if mode == "cluster":
        rank = clients["rank"].request("/health")
        assert rank["status"] == "success" and rank["data"]["ready"] is True


def test_mode_capabilities(clients, mode):
    config = clients["console"].request("/api/config")
    enabled = {key for key, value in config["features"].items() if value}
    assert enabled == ({"entities", "serving", "monitor"} if mode == "standalone" else
        {"recall", "entities", "serving", "dag", "monitor", "analytics", "airflow", "model"})
    if mode == "standalone":
        for path in ["/api/recall/releases/hot", "/api/recall/preview/new", "/api/dag-configs/openrec_daily_recall",
                     "/api/analytics/business", "/api/airflow/dags", "/api/models/features"]:
            clients["console"].request(path, expected=404)


def test_user_update_and_console_query(user, push, clients, poll):
    push("user", "UPDATE", [{"id": user, "name": "updated", "age": 31}])
    poll(lambda: business(clients["server"].request("/api/query/user/" + user)),
         lambda data: data and data.get("name") == "updated")
    assert clients["console"].request("/api/entities/users/" + user)["name"] == "updated"


def test_invalid_push_cannot_delete_or_change_existing_user(user, clients):
    server = clients["server"]
    row = {"id": user, "name": "unexpected"}
    for body in [{"cmd": cmd, "data": [row]} for cmd in (None, 2, "2")] + [
            {"cmd": "DELETE", "data": [row, None]}, {"data": [row, None]}]:
        server.request("/api/push/user", {"requestId": user, "body": body}, expected=400)
    stored = business(server.request("/api/query/user/" + user))
    assert stored and stored["name"] == "autotest", stored


def test_item_lifecycle(unique_id, push, clients, poll):
    path = "/api/query/item/" + unique_id
    row = {"id": unique_id, "title": "test item", "scene": "scene_0", "status": 1,
           "weight": 1, "category": "test", "tags": "test", "extFields": {},
           "pubTime": str(int(time.time()) - 60), "modifyTime": str(int(time.time()))}
    try:
        push("item", "INSERT", [row])
        poll(lambda: business(clients["server"].request(path)), lambda data: data and data.get("title") == "test item")
        push("item", "UPDATE", [{**row, "title": "updated item"}])
        poll(lambda: business(clients["server"].request(path)), lambda data: data and data.get("title") == "updated item")
        assert clients["console"].request("/api/entities/items/" + unique_id)["title"] == "updated item"
    finally:
        with cleanup_guard():
            push("item", "DELETE", [{"id": unique_id, "scene": "scene_0"}])
            poll(lambda: business(clients["server"].request(path)), lambda data: not data)


@pytest.mark.parametrize("route", ["/api/recommend", "/api/recommend/item"])
def test_recommendation_routes(route, clients, user, mode):
    data = business(clients["server"].request(route, {"requestId": user, "body": {
        "userId": user, "scene": "scene_0", "size": 8, "debug": True,
        "params": {"ab": "default", "query": "item"}}}))
    assert 0 < len(data["results"]) <= 8, data
    ids = [item["id"] for item in data["results"]]
    assert len(ids) == len(set(ids)), data
    for item in data["results"]:
        if mode == "standalone":
            assert item.get("rankScore") is None, item
        else:
            import math
            score = item.get("rankScore")
            assert type(score) in (int, float) and math.isfinite(score), item


def test_event_push_and_query(user, clients, push, poll):
    items = clients["web"].request("/api/tab/hot", params={"userId": user, "scene": "scene_0"})["items"]
    assert items
    item = items[0]["id"]
    push("event", "INSERT", [{"userId": user, "itemId": item, "scene": "scene_0", "type": "click",
         "value": "1", "time": str(int(time.time())), "traceId": user, "deviceId": "autotest"}])
    poll(lambda: clients["console"].request("/api/entities/events", params={
        "user_id": user, "scene": "scene_0", "event_type": "click"}), lambda data: item in str(data))


def test_user_text_recommendation(clients, user, mode):
    data = business(clients["server"].request("/api/recommend/user", {
        "requestId": user, "body": {"userId": user, "scene": "scene_0", "size": 8,
                                    "debug": True, "params": {"ab": "default", "query": "CN"}}}))
    results = data["results"]
    assert 0 < len(results) <= 8, data
    assert len({result["id"] for result in results}) == len(results), data
    if mode == "cluster":
        scores = [row["score"] for row in results]
        assert all(row.get("rankScore") is not None for row in results), results
        assert scores == sorted(scores, reverse=True), results
    assert any(node.get("channel") == "user_search" and node.get("status") == "SUCCESS"
               and node.get("candidateCount", 0) > 0 for node in data["recallDiagnostics"]), data


def test_graph_publish_rollback_validation(clients, unique_id):
    api = clients["console"]
    original = api.request("/api/serving-graph")["graph"]
    try:
        api.request("/api/serving-graph/experiments", {"name": unique_id})
        first = api.request("/api/serving-graph/publish", {"experiment": unique_id, "graph": original})
        changed = copy.deepcopy(original)
        changed["nodes"][0]["timeout"] += 10
        api.request("/api/serving-graph/publish", {"experiment": unique_id, "graph": changed})
        assert api.request("/api/serving-graph", params={"experiment": unique_id})["graph"] == changed
        api.request("/api/serving-graph/rollback", {"experiment": unique_id, "version": first["version"]})
        assert api.request("/api/serving-graph", params={"experiment": unique_id})["graph"] == original
        changed["nodes"][0]["timeout"] = 0
        api.request("/api/serving-graph/publish", {"experiment": unique_id, "graph": changed}, expected=400)
    finally:
        with cleanup_guard():
            api.request("/api/serving-graph/experiments/" + unique_id, method="DELETE")


def test_graph_experiment_enable_disable(clients, unique_id):
    api = clients["console"]
    try:
        api.request("/api/serving-graph/experiments", {"name": unique_id})
        graph = api.request("/api/serving-graph")["graph"]
        api.request("/api/serving-graph/publish", {"experiment": unique_id, "graph": graph})
        for enabled in [True, False]:
            api.request(f"/api/serving-graph/experiments/{unique_id}/enabled", {"enabled": enabled}, method="PUT")
            state = api.request("/api/serving-graph", params={"experiment": unique_id})
            assert state.get("experiments"), state
            assert state["experiments"][unique_id]["enabled"] is enabled, state
    finally:
        with cleanup_guard():
            api.request("/api/serving-graph/experiments/" + unique_id, method="DELETE")


@pytest.mark.cluster
@pytest.mark.parametrize("dag", ["openrec_daily_recall", "openrec_daily_user_recall"])
def test_dag_config_roundtrip(clients, dag):
    api = clients["console"]
    path = "/api/dag-configs/" + dag
    old = api.request(path)
    baseline = old["version"] or api.request(path + "/publish", old["config"])["version"]
    try:
        changed = {**old["config"], "retries": 0 if old["config"]["retries"] else 1}
        api.request(path + "/publish", changed)
        assert api.request(path)["config"] == changed
        api.request(path + "/rollback", {"version": baseline})
        assert api.request(path)["config"] == old["config"]
        api.request(path + "/publish", {**changed, "schedule": "invalid-cron"}, expected=400)
    finally:
        with cleanup_guard():
            api.request(path + "/rollback", {"version": baseline})
            assert api.request(path)["config"] == old["config"]


@pytest.mark.cluster
@pytest.mark.parametrize("algorithm", ["hot", "new", "item-cf-i2i", "content-i2i", "user-cf-u2i", "item-search", "user-search"])
def test_recall_catalog(clients, algorithm):
    data = clients["console"].request("/api/recall/releases/" + algorithm)
    assert data["active_indexes"] and data["releases"], data
    assert not any(name.endswith("-live") for name in data["indexes"])


@pytest.fixture
def verify_live_item(algorithm, unique_id, clients, push, poll):
    if algorithm != "new":
        yield lambda: None
        return

    def candidates():
        rows = clients["console"].request("/api/recall/preview/new", params={"scene": unique_id})
        return [row["id"] for row in rows]

    def verify():
        assert candidates() == [unique_id]

    try:
        push("item", "INSERT", [{"id": unique_id, "scene": unique_id, "title": "live",
                                  "pubTime": str(int(time.time()) - 5), "status": 1}])
        poll(candidates, lambda ids: ids == [unique_id])
        yield verify
    finally:
        with cleanup_guard():
            push("item", "DELETE", [{"id": unique_id}])
            poll(candidates, lambda ids: not ids)


@pytest.mark.cluster
@pytest.mark.parametrize("algorithm", ["hot", "new"])
def test_recall_switch_rollback(clients, algorithm, verify_live_item):
    api = clients["console"]
    path = "/api/recall/releases/" + algorithm
    before = api.request(path)
    assert len(before["active_indexes"]) == 1, before
    current = before["active_indexes"][0]
    candidates = [r["index"] for r in before["releases"] if r["published"] and not r["active"]]
    assert candidates, f"requires two published {algorithm} releases; run daily-recall first"
    try:
        api.request("/api/recall/releases/switch", {"algorithm": algorithm, "target_index": candidates[0]})
        assert api.request(path)["active_indexes"] == [candidates[0]]
        verify_live_item()
        api.request("/api/recall/releases/rollback", {"algorithm": algorithm, "target_index": current})
        assert api.request(path)["active_indexes"] == [current]
        verify_live_item()
    finally:
        with cleanup_guard():
            api.request("/api/recall/releases/switch", {"algorithm": algorithm, "target_index": current})
            assert api.request(path)["active_indexes"] == [current]


@pytest.mark.cluster
def test_airflow_runs_tasks(clients):
    from urllib.parse import quote
    api = clients["console"]
    assert api.request("/api/airflow/dags")["dags"]
    path = "/api/airflow/dags/openrec_daily_recall"
    assert api.request(path)["tasks"]
    runs = api.request(path + "/runs")["dag_runs"]
    assert runs, "bootstrap must leave an Airflow run"
    run = quote(runs[0]["dag_run_id"], safe="")
    tasks = api.request(path + f"/runs/{run}/tasks")
    assert tasks["task_instances"], tasks


@pytest.mark.cluster
def test_model_catalog_runtime_and_validation(clients):
    api = clients["console"]
    assert api.request("/api/models/features")["features"]
    runtime = api.request("/api/models/runtime")
    assert runtime["ready"] is True and runtime["model"], runtime
    assert "releases" in api.request("/api/models/releases/global")
    assert "dag_runs" in api.request("/api/models/training")
    api.request("/api/models/training", {}, expected=422)
    api.request("/api/models/releases/publish", {"scene": "global", "version": "x", "target_type": "invalid"}, expected=422)


@pytest.mark.cluster
def test_analytics_validation(clients):
    clients["console"].request("/api/analytics/business",
        params={"date_from": "2026-10-15", "date_to": "2026-10-14"}, expected=400)


def test_global_blacklist_filter_and_restore(clients, user):
    import subprocess
    def redis(*args):
        return subprocess.check_output(["docker", "exec", "redis", "redis-cli", "--raw", *args],
                                       text=True, timeout=30).splitlines()
    def recommend():
        clients["web"].request("/api/reset", {"userId": user, "scene": "scene_0"})
        return business(clients["server"].request("/api/recommend/item", {"requestId": user,
            "body": {"userId": user, "scene": "scene_0", "size": 12, "params": {"ab": "default"}}}))["results"]
    before = set(redis("SMEMBERS", "black"))
    candidate = recommend()[0]["id"]
    try:
        business(clients["server"].request("/api/operate/blacklist", {"requestId": user, "body": [candidate]}))
        assert candidate not in [item["id"] for item in recommend()]
    finally:
        with cleanup_guard():
            # Serialization may quote IDs; remove the exact newly added Redis member.
            added = set(redis("SMEMBERS", "black")) - before
            for member in added:
                redis("SREM", "black", member)
            assert set(redis("SMEMBERS", "black")) == before
    assert candidate in [item["id"] for item in recommend()], "positive control after blacklist restoration"


def test_graph_routing_roundtrip(clients, unique_id):
    api = clients["console"]
    before = api.request("/api/serving-graph").get("routing")
    assert isinstance(before, dict), "runtime must expose routing before safe edits are possible"
    changed = {**before, "routes": {**before.get("routes", {}), unique_id: "default"}}
    try:
        api.request("/api/serving-graph/routing", changed, method="PUT")
        assert api.request("/api/serving-graph")["routing"] == changed
    finally:
        with cleanup_guard():
            api.request("/api/serving-graph/routing", before, method="PUT")
            assert api.request("/api/serving-graph")["routing"] == before


@pytest.mark.cluster
@pytest.mark.parametrize("target,ids", [("item", ["item_0", "item_3"]), ("user", ["user_1", "user_2"])])
def test_rank_engine_scores_both_targets(clients, target, ids):
    import math
    for candidates in ({"candidate_ids": ids, "target_type": target}, {f"{target}_ids": ids}):
        value = clients["rank"].request("/model/score", {"user_id": "user_0", **candidates})
        assert value["status"] == "success" and value["code"] == 0, value
        assert set(value["data"]) == set(ids), value
        assert all(type(score) in (float, int) and math.isfinite(score) for score in value["data"].values()), value
    clients["rank"].request("/model/score", {"target_type": "invalid"}, expected=422)


def test_prometheus_metrics(clients, mode):
    assert "openrec_" in clients["server"].request("/actuator/prometheus")
    if mode == "cluster":
        assert "openrec_rank_" in clients["rank"].request("/metrics")


def test_experiment_identity_and_web_preview(clients, user, unique_id, push, mode):
    """Opt-in audience prevents test clients from capturing normal traffic."""
    console, web = clients["console"], clients["web"]
    path = "/api/experiments"
    catalog = console.request(path)
    if any(e["state"] in ("running", "promoted") and e["plan"]["scene"] == "scene_0"
           for e in catalog["experiments"]):
        pytest.skip("scene_0 already has an active experiment")
    body = {"key": unique_id, "definition": {
        "name": unique_id, "owner": "autotest", "hypothesis": "verify A/A",
        "scene": "scene_0", "attribute": "testCohort", "value": unique_id,
        "trafficBps": 10000}}
    created = console.request(path, body)
    identity = created["ab_id"]
    assert created == console.request(path, body)

    def state():
        return next(r for r in console.request(path)["experiments"] if r["plan"]["ab_id"] == identity)

    def change(action):
        current = state()
        return console.request(f"{path}/{identity}/actions", {
            "action": action, "key": unique_id + action, "actor": "autotest",
            "reason": "verify experiment lifecycle", "sampleUser": user,
            "expectedRevision": current["plan"]["revision"], "expectedVersion": current["version"]})

    def listing():
        return [r["ab_id"] for r in web.request(path)["activeExperiments"]]

    try:
        assert re.fullmatch(r"[0-9a-f]{8}", identity)
        assert identity not in listing()
        change("start")
        assert listing().count(identity) == 1
        request = {"userId": user, "scene": "scene_0", "type": "click", "size": 5,
                   "params": {"placement": "guess", "testCohort": unique_id}}
        preview = console.request(f"{path}/{identity}/preview", {
            "userId": user, "scene": "scene_0", "params": request["params"]})
        assert preview["matched"] and preview["context"]["group_id"] in ("A", "B")
        before = web.request("/api/state", params={"userId": user})["counters"]
        params = {"userId": user, "scene": "scene_0", "ab_id": identity, "revision": 1, "group_id": "B"}
        manual = web.request("/api/tab/guess", params=params)
        assert manual["context"]["source"] == "preview" and manual["context"]["group_id"] == "B"
        assert manual["context"]["ab_id"] == identity and manual["count"] > 0
        assert web.request("/api/state", params={"userId": user})["counters"] == before
        result = business(clients["server"].request("/api/recommend/item", {
            "requestId": unique_id, "body": request}))
        assert result["context"]["group_id"] == preview["context"]["group_id"]
        assert result["context"]["ab_id"] == identity and result["context"]["source"] == "experiment"
        assert result["context"]["traceId"] != manual["context"]["traceId"]
        context = result["context"]
        assert context["requestId"] == unique_id
        feedback = {"userId": user, "itemId": result["results"][0]["id"], "scene": request["scene"],
                    "position": 1, "time": str(int(time.time())), "value": "1",
                    "traceId": context["traceId"], "requestId": context["requestId"]}
        for action in ("expose", "click", "click"):
            # Retry the same logical click. Both ingestion paths must attribute it once.
            push("event", "INSERT", [dict(feedback, type=action, eventId=unique_id + action)])

        reports = f"{path}/{identity}/reports"
        arm = context["group_id"]
        # The decision and behavior streams commit independently in Cluster.
        report = eventually(
            lambda: console.request(reports, method="POST", params={"revision": 1}),
            lambda data: data["groups"][arm]["clicked"] > 0,
            timeout=180 if mode == "cluster" else 5, interval=5)
        assert report["cluster"] == (mode == "cluster")
        assert report["blockers"], "an incomplete A/A test must not qualify for promotion"
        stats = report["groups"][arm]
        assert all(stats[key] == 1 for key in ("requests", "users", "cards", "clicked", "converters", "items")), stats
        assert stats["invalid"] == stats["missing"] == 0, stats
        assert report["groups"]["B" if arm == "A" else "A"]["requests"] == 0
        history = console.request(reports, params={"revision": 1, "report_id": report["id"]})
        assert report["id"] in history["batches"] and history["report"] == report
        change("pause")
        assert identity not in listing()
        web.request("/api/tab/guess", params=params, expected=409)
    finally:
        with cleanup_guard():
            change("stop")
