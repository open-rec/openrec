"""Build both daily recall DAGs from their ordered publication plans."""

import json
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from openrec_workflows import CATALOG, dag_metadata, daily_defaults, probe_channels

RUNNER = "http://rec-algorithm-runner:8090"
REC_SERVER = "http://rec-server:13579"
REC_CONSOLE = "http://rec-console:8095"
CONFIG_DIR = Path("/opt/openrec/dag-config")


def _request(url, body=None, timeout=30):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = response.read().decode()
            return json.loads(payload) if payload else {}
    except urllib.error.HTTPError as error:
        detail = error.read().decode(errors="replace")
        raise RuntimeError("%s returned HTTP %s: %s" % (url, error.code, detail)) from error


def read_config(dag_id):
    defaults = daily_defaults(dag_id)
    try:
        override = json.loads((CONFIG_DIR / (dag_id + ".json")).read_text())
    except (OSError, ValueError):
        return defaults
    return {**defaults, **override}


def publish_recall(target, algorithm, business_date, revision, retention):
    user = target == "user"
    table = "user_text_search" if user and algorithm == "text_search" else algorithm
    body = {
        "algorithm": algorithm, "date": business_date, "revision": revision,
        "output_table": "openrec.recall_" + table, "max_index_versions": retention,
    }
    if user:
        body["target_type"] = target
    response = _request(RUNNER + "/jobs/recall", body=body, timeout=7500)
    if response.get("status") != "success":
        raise RuntimeError("%s publish failed: %s" % (algorithm, response))
    result = {"algorithm": algorithm, "date": business_date, "revision": revision}
    if not user:
        result["sequence_aliases"] = response.get("sequence_aliases", [])
    return result


def verify_recall(dag_id, business_date, revision, algorithms, conf, sequence_release=None):
    definition = CATALOG["workflows"][dag_id]
    target = definition["target"]
    by_id = {row["id"]: row for row in definition["algorithms"]}
    version = business_date.replace("-", "")
    for algorithm in algorithms:
        if algorithm == "item_seq_emb":
            aliases = _request(REC_CONSOLE + "/api/recall/sequence-aliases")
            # A daily batch can cover fewer scenes than the bootstrap data.
            expected_aliases = (sequence_release or {}).get("sequence_aliases")
            if not expected_aliases or any(aliases.get(alias) != [f"{alias}-{version}-{revision}"]
                                           for alias in expected_aliases):
                raise RuntimeError("sequence alias version mismatch: %s" % aliases)
            continue
        table = by_id[algorithm]["table"]
        expected = f"openrec-recall-{table}-{version}-{revision}"
        release = _request(REC_CONSOLE + "/api/recall/releases/" + table)
        if release.get("active_indexes") != [expected]:
            raise RuntimeError("%s alias did not activate %s: %s" % (algorithm, expected, release))

    if "probe" in conf:
        probe = conf["probe"]
    else:
        try:
            probe = json.loads((CONFIG_DIR / "probes.json").read_text()).get(target)
        except FileNotFoundError:
            probe = None
    if not probe:
        return {"aliases": "verified", "online": "skipped", "reason": "no probe configured"}
    if not all(probe.get(field) for field in ("userId", "scene", "query")):
        raise ValueError("probe requires userId, scene and query")
    user = target == "user"
    identity = "daily-user-recall-smoke" if user else "daily-recall-smoke"
    body = {"scene": probe["scene"], "size": 50, "userId": probe["userId"], "deviceId": identity,
            "debug": True, "params": {"query": probe["query"]}}
    if not user:
        body["type"] = "click"
    response = _request(REC_SERVER + ("/api/recommend/user" if user else "/api/recommend"),
                        body={"requestId": identity, "body": body})
    if response.get("code") != 200 or response.get("status") is not True:
        raise RuntimeError("recommendation failed: %s" % response)
    diagnostics = (response.get("data") or {}).get("recallDiagnostics") or []
    channels = {entry.get("channel") for entry in diagnostics
                if entry.get("status") == "SUCCESS" and entry.get("candidateCount", 0) > 0}
    # NewNode applies a wall-clock freshness window even during historical backfills.
    missing = probe_channels(dag_id, algorithms) - channels
    if missing:
        raise RuntimeError("online %s recall misses channels %s: %s" % (target, sorted(missing), response))
    return {"aliases": "verified", "online": "verified"}


def build_daily_dag(dag_id):
    from airflow.sdk import dag, task

    definition = CATALOG["workflows"][dag_id]
    target = definition["target"]
    config = read_config(dag_id)
    algorithms = config["algorithms"]
    tables = {row["id"]: row["table"] for row in definition["algorithms"]}

    @dag(**dag_metadata(dag_id), schedule=config["schedule"],
         start_date=datetime(2026, 1, 1, tzinfo=timezone.utc), catchup=False, max_active_runs=1)
    def daily_recall():
        @task(retries=config["retries"], retry_delay=timedelta(minutes=config["retry_delay_minutes"]))
        def publish(algorithm, business_date, revision):
            return publish_recall(target, algorithm, business_date, revision, config["max_index_versions"])

        # Newly activated item indexes and rank batches may need a cold-start request.
        retry = dict(retries=6, retry_delay=timedelta(seconds=10)) if target == "item" else {}

        @task(**retry)
        def verify_aliases_and_online_recall(business_date, revision, algorithms, sequence_release=None, **context):
            conf = getattr(context.get("dag_run"), "conf", None) or {}
            return verify_recall(dag_id, business_date, revision, algorithms, conf, sequence_release)

        # Manual runs may not have an interval. Keep the fallback outside dict.get().
        business_date = ("{{ dag_run.conf['business_date'] if dag_run and dag_run.conf.get('business_date') "
                         "else (data_interval_start | ds) }}")
        revision = "{{ dag_run.conf.get('revision', '%s') if dag_run else '%s' }}" % (
            config["default_revision"], config["default_revision"])
        published = [publish.override(task_id="publish-" + tables[key])(
            key, business_date, revision) for key in algorithms]
        sequence_release = dict(zip(algorithms, published)).get("item_seq_emb")
        verified = verify_aliases_and_online_recall(business_date, revision, algorithms, sequence_release)
        for upstream, downstream in zip(published, published[1:]):
            upstream >> downstream
        published[-1] >> verified

    return daily_recall()
