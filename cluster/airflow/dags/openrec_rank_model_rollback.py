"""Roll rank-engine back to one retained evaluated model version."""

import json
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from airflow.sdk import Param, dag, task

# The Airflow --local CLI parses files without the scheduler's bundle path.
dag_file = Path(__file__)
if str(dag_file.parent) not in sys.path:
    sys.path.append(str(dag_file.parent))

from openrec_workflows import dag_metadata
from openrec_workflows.endpoints import REC_CONSOLE


@dag(
    **dag_metadata(dag_file.stem),
    schedule=None,
    catchup=False,
    start_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
    params={"scene": Param("global", type="string"),
            "target_type": Param("item", enum=["item", "user"]),
            "target_version": Param("", type=["null", "string"])},
)
def rollback_model():
    @task
    def rollback(**context):
        conf, params = context["dag_run"].conf or {}, context["params"]
        body = {"target_type": conf.get("target_type", params["target_type"]),
                "scene": conf.get("scene", params["scene"]),
                "target_version": conf.get("target_version") or params.get("target_version") or None}
        request = urllib.request.Request(
            REC_CONSOLE + "/api/models/releases/rollback",
            data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(request, timeout=90) as response:
            result = json.loads(response.read())
        if not result.get("active_version"):
            raise RuntimeError("model rollback returned invalid result: %s" % result)
        return result

    rollback()


rollback_model()
