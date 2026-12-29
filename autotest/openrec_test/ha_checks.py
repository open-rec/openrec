"""Concurrent publication checks for a disposable, initially idle HA deployment."""
from concurrent.futures import ThreadPoolExecutor
import json
import secrets
from threading import Barrier
from urllib import error, request

ROOT = "/internal/serving-graph"


def invoke(url, body=None, *, token=None, method=None, timeout=60):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["X-OpenRec-Token"] = token
    req = request.Request(url, data=json.dumps(body).encode() if body is not None else None,
                          headers=headers, method=method)
    with request.build_opener(request.ProxyHandler({})).open(req, timeout=timeout) as reply:
        result = json.load(reply)
    if isinstance(result, dict) and result.get("status") is False:
        raise RuntimeError(f"Unexpected business failure from {url}: {result.get('code')}")
    return result


def race(actions):
    """Start both HTTP calls together. Only an explicit conflict counts as a rejected write."""
    barrier = Barrier(len(actions))

    def run(action):
        barrier.wait(timeout=10)
        try:
            return 200, action()
        except error.HTTPError as exc:
            if exc.code != 409:
                raise
            return 409, None

    with ThreadPoolExecutor(len(actions)) as pool:
        return list(pool.map(run, actions))


def single_winner(results):
    if sorted(code for code, _ in results) != [200, 409]:
        raise AssertionError(f"Expected one success and one conflict, got {[r[0] for r in results]}")
    return next(result for code, result in results if code == 200)


def publish_competing_snapshots(servers, token, wait_for):
    def catalog(base):
        return invoke(base + ROOT + "/plans", token=token)["data"]

    def revision(base):
        state = invoke(base + ROOT + "/sync", token=token)
        if state["synchronized"] and state["desired"] == state["current"]:
            return state["current"]
        return None

    first, other = servers
    old = catalog(first)
    before = revision(first)
    if old["plans"] or not before or old != catalog(other) or before != revision(other):
        raise RuntimeError("Expected an empty, synchronized experiment catalog")
    data = {"expected": old["generation"], "plans": [], "sampleUser": "user_0"}
    result = single_winner(race([
        lambda base=base: invoke(base + ROOT + "/plans", data, method="PUT", token=token)
        for base in servers
    ]))["data"]
    if result["generation"] == old["generation"]:
        raise AssertionError("Publication did not rotate the generation")
    wait_for("one committed revision after competing writers", lambda:
             all(revision(base) == before + 1 and catalog(base) == result for base in servers))
    return before + 1


def start_experiment(consoles, cohort):
    """Race a retry of one creation, then two distinct starts with the same version."""
    body = {"key": cohort, "definition": {
        "name": cohort, "owner": "autotest", "hypothesis": "verify attribution across failover",
        "scene": "scene_0", "attribute": "testCohort", "value": cohort, "trafficBps": 10000}}
    responses = race([lambda base=base: invoke(base + "/api/experiments", body)
                      for base in consoles])
    if responses[0] != responses[1] or responses[0][0] != 200:
        raise AssertionError("Idempotent experiment creation diverged")
    created = responses[0][1]
    identity = created["ab_id"]
    payload = {"action": "start", "actor": "autotest", "reason": "verify concurrent start",
               "sampleUser": "user_0", "expectedRevision": created["revision"],
               "expectedVersion": created["version"]}
    uri = f"/api/experiments/{identity}/actions"
    winner = single_winner(race([
        lambda base=base: invoke(base + uri, dict(payload, key=secrets.token_hex(12)))
        for base in consoles
    ]))
    if winner["version"] != created["version"] + 1 or winner["state"] != "running":
        raise AssertionError("Unexpected experiment transition")
    for base in consoles:
        state = invoke(base + "/api/experiments")
        if not state["synced"] or state["active"] != [identity]:
            raise AssertionError("Console registry diverged from the live plan")
    print("PASS duplicate creation and stale experiment edit across consoles", flush=True)
    return winner


def attribution_requests(server, cohort, identity, users):
    """Keep one trace per user so first-list conversion counts are known before aggregation."""
    samples = []
    for user in users:
        rid = secrets.token_hex(12)
        data = invoke(server + "/api/recommend/item", {"requestId": rid, "body": {
            "userId": user, "scene": "scene_0", "type": "click", "size": 5,
            "params": {"placement": "guess", "testCohort": cohort}}})["data"]
        context = data["context"]
        if (context["source"] != "experiment" or context["ab_id"] != identity
                or context["revision"] != 1 or context["requestId"] != rid
                or context["group_id"] not in ("A", "B") or not data["results"]):
            raise AssertionError("Assignment did not match the live experiment")
        samples.append((context["group_id"], {
            "userId": user, "scene": "scene_0", "position": 1, "value": "1",
            "itemId": data["results"][0]["id"], "requestId": rid, "traceId": context["traceId"]}))
    if len({s["traceId"] for _, s in samples}) != len(samples):
        raise AssertionError("Two requests received the same trace")
    return samples


def send_feedback(server, samples, timestamp):
    rows = []
    for _, sample in samples:
        for kind in ("expose", "click", "click"):
            rows.append(dict(sample, type=kind, eventId=sample["requestId"] + kind, time=str(timestamp)))
    # A different request ID must never convert, even with a genuine trace, user and item.
    rows.append(dict(rows[0], requestId="unrelated", eventId=secrets.token_hex(12), type="click"))
    invoke(server + "/api/push/event", {"requestId": secrets.token_hex(12),
                                        "body": {"cmd": "INSERT", "data": rows}})


def verify_attribution(report, samples):
    if not report["cluster"] or not report["blockers"] or report["lost"]:
        raise AssertionError("Incomplete A/A experiment must remain blocked without losing facts")
    for arm in "AB":
        expected = sum(group == arm for group, _ in samples)
        if not expected:
            raise AssertionError("Both arms must be represented")
        row = report["groups"][arm]
        checks = dict.fromkeys(("requests", "users", "cards", "clicked", "converters"), expected)
        checks.update(invalid=int(samples[0][0] == arm), overlap=0, missing=0, errors=0, empty=0,
                      timedOut=0, degraded=0)
        for key, count in checks.items():
            if row[key] != count:
                raise AssertionError(f"{arm} {key} expected {count}, received {row[key]}")
