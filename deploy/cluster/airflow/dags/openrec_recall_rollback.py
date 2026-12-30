"""Manually roll one recall alias back to a retained Elasticsearch index."""

import json
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from airflow.sdk import dag, task

# The Airflow --local CLI parses files without the scheduler's bundle path.
dag_file = Path(__file__)
if str(dag_file.parent) not in sys.path:
    sys.path.append(str(dag_file.parent))

from openrec_workflows import dag_metadata
from openrec_workflows.endpoints import REC_CONSOLE


@dag(
    **dag_metadata(dag_file.stem),
    schedule=None,
    start_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
    catchup=False,
    max_active_runs=1,
)
def openrec_recall_rollback():
    @task
    def rollback(algorithm, target_index):
        body = {"algorithm": algorithm}
        if target_index:
            body["target_index"] = target_index
        request = urllib.request.Request(
            REC_CONSOLE + "/api/recall/releases/rollback",
            data=json.dumps(body).encode(),
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                result = json.loads(response.read().decode())
        except urllib.error.HTTPError as error:
            raise RuntimeError(error.read().decode(errors="replace")) from error
        if not result.get("index") or not result.get("alias"):
            raise RuntimeError("rollback returned an invalid result: %s" % result)
        return result

    rollback(
        "{{ dag_run.conf.get('algorithm', '') if dag_run else '' }}",
        "{{ dag_run.conf.get('target_index', '') if dag_run else '' }}",
    )


openrec_recall_rollback()
