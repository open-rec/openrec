"""Compute daily recall tables and atomically publish them to Elasticsearch."""

import json
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

from airflow.sdk import dag, task


RUNNER = "http://rec-algorithm-runner:8090"
REC_SERVER = "http://rec-server:13579"
REC_CONSOLE = "http://rec-console:8095"
DEFAULT_CONFIG = {
    "schedule": "0 2 * * *",
    "algorithms": ["hot", "new", "item_cf_i2i", "content_i2i", "user_cf_u2i", "item_seq_emb", "text_search"],
    "default_revision": "r001", "max_index_versions": 2,
    "retries": 1, "retry_delay_minutes": 5,
}
SERVING_TABLES = {
    "query_title_emb": "query-title-emb",
    "hot": "hot", "new": "new", "item_cf_i2i": "item-cf-i2i",
    "content_i2i": "content-i2i", "user_cf_u2i": "user-cf-u2i", "text_search": "item-search",
    "item_seq_emb": "item-seq-emb",
}
RECALL_TYPES = {
    "query_title_emb": "query_title_emb",
    "hot": "hot", "new": "new", "item_cf_i2i": "item_cf_i2i",
    "content_i2i": "content_i2i", "user_cf_u2i": "user_cf_u2i",
    "item_seq_emb": "item_seq_emb", "text_search": "item_search",
}
CONFIG_PATH = Path("/opt/openrec/dag-config/openrec_daily_recall.json")
try:
    CONFIG = {**DEFAULT_CONFIG, **json.loads(CONFIG_PATH.read_text())}
except (OSError, ValueError):
    CONFIG = DEFAULT_CONFIG


def publish_task_id(algorithm):
    return "publish-" + SERVING_TABLES[algorithm]


def _request(url, method="GET", body=None, headers=None, timeout=30, context=None):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=context) as response:
            payload = response.read().decode()
            return json.loads(payload) if payload else {}
    except urllib.error.HTTPError as error:
        payload = error.read().decode(errors="replace")
        raise RuntimeError("%s returned HTTP %s: %s" % (url, error.code, payload)) from error


@dag(
    dag_id="openrec_daily_recall",
    schedule=CONFIG["schedule"],
    start_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
    catchup=False,
    max_active_runs=1,
    tags=["openrec", "recall", "daily"],
    description="Spark daily recall tables -> versioned ES indexes -> atomic online switch",
)
def openrec_daily_recall():
    @task(retries=CONFIG["retries"],
          retry_delay=timedelta(minutes=CONFIG["retry_delay_minutes"]))
    def publish(algorithm, business_date, revision):
        response = _request(
            RUNNER + "/jobs/recall",
            method="POST",
            headers={"Content-Type": "application/json"},
            body={
                "algorithm": algorithm,
                "date": business_date,
                "revision": revision,
                "output_table": "openrec.recall_%s" % algorithm,
                "max_index_versions": CONFIG["max_index_versions"],
            },
            timeout=7500,
        )
        if response.get("status") != "success":
            raise RuntimeError("%s publish failed: %s" % (algorithm, response))
        return {"algorithm": algorithm, "date": business_date, "revision": revision,
                "sequence_aliases": response.get("sequence_aliases", [])}

    # Newly activated indexes and rank batches may need a cold-start request.
    # Keep checking all channels; retry transient latency just like bootstrap.
    @task(retries=6, retry_delay=timedelta(seconds=10))
    def verify_aliases_and_online_recall(business_date, revision, algorithms, sequence_release=None, **context):
        version = business_date.replace("-", "")
        for algorithm in algorithms:
            if algorithm == "item_seq_emb":
                aliases = _request(REC_CONSOLE + "/api/recall/sequence-aliases")
                # A daily batch may cover only some of the bootstrapped scenes.
                expected_aliases = (sequence_release or {}).get("sequence_aliases")
                if not expected_aliases or any(aliases.get(alias) != [f"{alias}-{version}-{revision}"]
                                               for alias in expected_aliases):
                    raise RuntimeError("sequence alias version mismatch: %s" % aliases)
                continue
            serving_table = SERVING_TABLES[algorithm]
            expected = "openrec-recall-%s-%s-%s" % (serving_table, version, revision)
            release = _request("%s/api/recall/releases/%s" % (REC_CONSOLE, serving_table))
            active = release.get("active_indexes") or []
            if active != [expected]:
                raise RuntimeError("%s active indexes are %s, expected %s" %
                                   (algorithm, active, expected))

        conf = getattr(context.get("dag_run"), "conf", None) or {}
        if "probe" in conf:
            probe = conf["probe"]
        else:
            try:
                probes = json.loads(CONFIG_PATH.with_name("probes.json").read_text())
                probe = probes.get("item")
            except FileNotFoundError:
                probe = None
        if not probe:
            return {"aliases": "verified", "online": "skipped", "reason": "no probe configured"}
        if not all(probe.get(field) for field in ("userId", "scene", "query")):
            raise ValueError("probe requires userId, scene and query")
        response = _request(
            REC_SERVER + "/api/recommend", method="POST",
            headers={"Content-Type": "application/json"},
            body={"requestId": "daily-recall-smoke", "body": {
                "scene": probe["scene"], "size": 50, "userId": probe["userId"],
                "deviceId": "daily-recall-smoke", "type": "click", "debug": True,
                "params": {"query": probe["query"]},
            }},
        )
        if response.get("code") != 200 or response.get("status") is not True:
            raise RuntimeError("recommendation failed: %s" % response)
        diagnostics = (response.get("data") or {}).get("recallDiagnostics") or []
        channels = {entry.get("channel") for entry in diagnostics
                    if entry.get("status") == "SUCCESS" and entry.get("candidateCount", 0) > 0}
        # NewNode intentionally applies a wall-clock freshness window. A valid
        # backfill (or future-dated acceptance fixture) may therefore publish a
        # non-empty new index without returning that channel online.
        online_channels = {RECALL_TYPES[item] for item in algorithms if item != "new"}
        missing = online_channels - channels
        if missing:
            raise RuntimeError("online recall misses channels %s: %s" % (sorted(missing), response))
        return {"aliases": "verified", "online": "verified"}

    # Keep the fallback outside dict.get(): Airflow 3/Jinja eagerly renders
    # function arguments, while manually triggered runs have no data interval.
    business_date = "{{ dag_run.conf['business_date'] if dag_run and dag_run.conf.get('business_date') else (data_interval_start | ds) }}"
    revision = "{{ dag_run.conf.get('revision', '%s') if dag_run else '%s' }}" % (
        CONFIG["default_revision"], CONFIG["default_revision"])
    published = [publish.override(task_id=publish_task_id(algorithm))(
        algorithm, business_date, revision) for algorithm in CONFIG["algorithms"]]
    sequence_release = dict(zip(CONFIG["algorithms"], published)).get("item_seq_emb")
    verified = verify_aliases_and_online_recall(
        business_date, revision, CONFIG["algorithms"], sequence_release)
    for upstream, downstream in zip(published, published[1:]):
        upstream >> downstream
    published[-1] >> verified


openrec_daily_recall()
