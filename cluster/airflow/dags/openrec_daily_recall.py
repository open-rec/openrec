"""Airflow DAG for daily item recall publication and online checks."""

import sys
from pathlib import Path

# The Airflow --local CLI parses files without the scheduler's bundle path.
dag_file = Path(__file__)
if str(dag_file.parent) not in sys.path:
    sys.path.append(str(dag_file.parent))

from openrec_workflows.daily import build_daily_dag

dag = build_daily_dag(dag_file.stem)
