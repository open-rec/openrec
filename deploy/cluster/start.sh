#!/usr/bin/env bash
set -Eeuo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODE=cluster
source "${SCRIPT_DIR}/../common/startup.sh"

SPARK_PID_FILE="/tmp/openrec-data-processor.pid"
SPARK_LOG_FILE="/tmp/openrec-data-processor.log"
LOCAL_MODE=false

usage() {
  cat <<EOF
Usage: ${0##*/} [--local] [--gpu] [--reuse-images]

  --gpu    Request one NVIDIA GPU for ranking.
  --local  Use mainland mirrors for supported public images and build dependencies.
  --reuse-images  Run current source with existing local images; never build or pull images.
  -h, --help  Show this help.

Explicit RANK_BASE_IMAGE / RANK_PIP_INDEX_URL and RANK_TRAINING_BASE_IMAGE /
RANK_TRAINING_PIP_INDEX_URL values take precedence over --local defaults.
SPARK_PIP_INDEX_URL and CONSOLE_PIP_INDEX_URL can override the shared mirror.
EOF
}

while (($#)); do
  case "$1" in
    --local) LOCAL_MODE=true; export OPENREC_LOCAL=true ;;
    --gpu) export OPENREC_GPU=true ;;
    --reuse-images) export OPENREC_REUSE_IMAGES=true ;;
    -h|--help) usage; exit 0 ;;
    *) usage >&2; echo "error: unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done

if [[ "${LOCAL_MODE}" == true ]]; then
  : "${RANK_BASE_IMAGE:=pytorch/pytorch:2.10.0-cuda12.8-cudnn9-runtime}"
  : "${RANK_PIP_INDEX_URL:=https://pypi.tuna.tsinghua.edu.cn/simple}"
  # Training copies /opt/conda into Spark; newer serving bases use system Python.
  : "${RANK_TRAINING_BASE_IMAGE:=mirrors-ssl.aliyuncs.com/pytorch/pytorch:2.8.0-cuda12.9-cudnn9-devel}"
  : "${RANK_TRAINING_PIP_INDEX_URL:=${RANK_PIP_INDEX_URL}}"
  export SPARK_PIP_INDEX_URL="${SPARK_PIP_INDEX_URL:-$RANK_PIP_INDEX_URL}"
  export CONSOLE_PIP_INDEX_URL="${CONSOLE_PIP_INDEX_URL:-$RANK_PIP_INDEX_URL}"
  export RANK_BASE_IMAGE RANK_PIP_INDEX_URL
  export RANK_TRAINING_BASE_IMAGE RANK_TRAINING_PIP_INDEX_URL
fi

cleanup_on_error() {
  local status=$?
  trap - ERR
  # Compose down removes containers and their logs. Save the evidence first so
  # the CI artifact still contains graph node failures and rank-engine errors.
  local failure_dir="${LOG_DIR}/failure-$(date -u +%Y%m%dT%H%M%SZ)-${BASHPID}"
  mkdir -p "${failure_dir}" || true
  docker compose -f "${SCRIPT_DIR}/docker-compose.yml" logs --no-color --tail 2000 \
    >"${failure_dir}/business.log" 2>&1 || true
  docker logs --tail 200 hiveserver2 \
    >"${failure_dir}/hiveserver2.log" 2>&1 || true
  docker logs --tail 2000 airflow-scheduler \
    >"${failure_dir}/airflow.log" 2>&1 || true
  docker exec spark-master tail -n 500 "${SPARK_LOG_FILE}" \
    >"${failure_dir}/data-processor.log" 2>&1 || true
  echo "startup failed; see ${failure_dir} for diagnostics. Stopping OpenRec services." >&2
  "${SCRIPT_DIR}/stop.sh" "${cleanup_options[@]}" || true
  exit "${status}"
}

if [[ "${LOCAL_MODE}" == true ]]; then note "Local mirrors selected"; fi

# Check before preparing models or arming rollback. Existing deployments belong to their caller.
note "Checking prerequisites for $MODE"
openrec_check_tools
source "${SCRIPT_DIR}/init.sh"
openrec_lock_startup
openrec_check_ports
openrec_check_web_pid
openrec_prepare_images

if [[ -n "${OPENREC_CLUSTER_CPU_LAYOUT:-}" ]]; then
  if [[ -n "${OPENREC_CLUSTER_REC_CPUSET:-}${OPENREC_CLUSTER_RANK_CPUSET:-}${OPENREC_CLUSTER_ES_CPUSET:-}${OPENREC_CLUSTER_REDIS_CPUSET:-}" ]]; then
    die "Choose OPENREC_CLUSTER_CPU_LAYOUT or manual per-service CPU sets"
  fi
  placement="$(python3 "${WORKSPACE}/openrec/scripts/runtime/service-cpus.py" --cluster "${OPENREC_CLUSTER_CPU_LAYOUT}")"
  if [[ -n "$placement" ]]; then
    read -r OPENREC_CLUSTER_REC_CPUSET OPENREC_CLUSTER_RANK_CPUSET OPENREC_CLUSTER_ES_CPUSET OPENREC_CLUSTER_REDIS_CPUSET <<<"$placement"
    export OPENREC_CLUSTER_REC_CPUSET OPENREC_CLUSTER_RANK_CPUSET OPENREC_CLUSTER_ES_CPUSET OPENREC_CLUSTER_REDIS_CPUSET
    note "Cluster CPUs for rec-server, rank-engine, Elasticsearch and Redis in order are $placement"
  else
    note "No suitable local CPU topology for Cluster placement. Using Docker scheduling."
  fi
fi

openrec_prepare_init

openrec_prepare_build

wait_for_es_documents() {
  local name="$1" index="$2" attempts="${3:-30}" response="" i
  for ((i = 1; i <= attempts; i++)); do
    response="$(docker exec elasticsearch curl -fksS -u elastic:openrec-es-password \
      "https://localhost:9200/${index}/_count" 2>/dev/null || true)"
    if grep -Eq '"count"[[:space:]]*:[[:space:]]*[1-9][0-9]*' <<<"${response}"; then
      return 0
    fi
    sleep 1
  done
  die "${name} is missing or empty after ${attempts}s: ${response:-no response}"
}

run_airflow_dag() {
  local dag_id="$1" run_id="$2" output state attempt loaded=false
  note "Waiting for Airflow DAG ${dag_id}"
  for attempt in {1..60}; do
    if docker exec airflow-api-server airflow dags list -o plain 2>/dev/null \
        | grep -Fq "${dag_id}"; then
      loaded=true
      break
    fi
    sleep 2
  done
  [[ "${loaded}" == true ]] || die "Airflow did not load DAG ${dag_id}"

  docker exec airflow-api-server airflow dags unpause -y "${dag_id}" >/dev/null
  docker exec airflow-api-server airflow dags trigger -r "${run_id}" "${dag_id}" >/dev/null
  note "Waiting for Airflow run ${run_id}"
  for attempt in {1..180}; do
    # Airflow 3 can emit log records around the selected output format. Scan the mixed stream for
    # the JSON value instead of assuming stdout is one clean JSON document.
    output="$(docker exec airflow-api-server airflow dags list-runs "${dag_id}" -o json 2>&1)"
    state="$(python3 -c '
import json, sys
payload = sys.stdin.read()
run_id = sys.argv[1]
decoder = json.JSONDecoder()
state = ""
for offset, char in enumerate(payload):
    if char not in "[{":
        continue
    try:
        value, _ = decoder.raw_decode(payload, offset)
    except json.JSONDecodeError:
        continue
    runs = value if isinstance(value, list) else [value]
    state = next((run.get("state", "") for run in runs
                  if isinstance(run, dict) and run.get("run_id") == run_id), "")
    if state:
        break
print(state)
' "${run_id}" <<<"${output}")"
    case "${state}" in
      success) return 0 ;;
      failed)
        echo "Airflow task states for failed run ${run_id}:" >&2
        docker exec airflow-api-server \
          airflow tasks states-for-dag-run "${dag_id}" "${run_id}" -o table >&2 || true
        echo "Airflow task log excerpts for failed run ${run_id}:" >&2
        docker logs --tail 1000 airflow-scheduler 2>&1 \
          | grep -F "run_id=${run_id}" >&2 || true
        die "Airflow DAG ${dag_id} failed (run ${run_id})"
        ;;
    esac
    sleep 2
  done
  die "Airflow DAG ${dag_id} timed out (run ${run_id}, last state ${state:-unknown})"
}

if [[ "$OPENREC_BUNDLE" != true && "${OPENREC_REUSE_IMAGES:-false}" != true ]]; then
  note "Building the cluster infrastructure images"
  "${SCRIPT_DIR}/../platform/platform.sh" cluster build
fi

# Only roll back once this invocation starts services. Preserve a platform
# that was already in use before we started.
cleanup_options=()
if [[ "${running_containers}" == *"|openrec-bigdata|"* ]]; then
  cleanup_options+=(--keep-platform)
fi
trap cleanup_on_error ERR
note "Starting the complete cluster platform"
"${SCRIPT_DIR}/../platform/platform.sh" cluster up
note "Waiting for the Airflow scheduler heartbeat"
airflow_scheduler_ready=false
for attempt in {1..60}; do
  if docker exec airflow-scheduler airflow jobs check \
      --job-type SchedulerJob --hostname airflow-scheduler >/dev/null 2>&1; then
    airflow_scheduler_ready=true
    break
  fi
  sleep 2
done
[[ "${airflow_scheduler_ready}" == true ]] || die "Airflow scheduler did not become ready"
note "Waiting for the HiveServer2 Thrift listener"
wait_for_hiveserver2
"${SCRIPT_DIR}/../platform/platform.sh" cluster smoke

openrec_build_java

note "Installing Hive daily-partition entity tables"
docker cp "${WORKSPACE}/data-processor/sql/openrec_entities.sql" hiveserver2:/tmp/openrec_entities.sql
docker exec hiveserver2 beeline -u jdbc:hive2://hiveserver2:10000 -n hive \
  -f /tmp/openrec_entities.sql >/dev/null

note "Starting Spark data-processor"
if docker exec spark-master test -f "${SPARK_PID_FILE}"; then
  old_spark_pid="$(docker exec spark-master cat "${SPARK_PID_FILE}" | tr -d '\r')"
  docker exec spark-master kill -0 "${old_spark_pid}" 2>/dev/null \
    && die "Spark data-processor is already running (container pid ${old_spark_pid})"
fi
spark_jar="$BUILD_DIR/data-processor/spark/target/rec-spark-0.2.7.jar"
if [[ "$OPENREC_BUNDLE" == true ]]; then spark_jar="$DEPLOY_DIR/bundle/spark.jar"; fi
docker cp "$spark_jar" \
  spark-master:/tmp/openrec-data-processor.jar
# The driver passes the TLS configuration to the distributed item sinks.
OPENREC_ES_PASSWORD="$(docker exec elasticsearch printenv ELASTIC_PASSWORD)"
OPENREC_ES_CA="$(docker exec elasticsearch cat /usr/share/elasticsearch/config/certs/ca/ca.crt | base64 | tr -d '\r\n')"
[[ -n "${OPENREC_ES_PASSWORD}" && -n "${OPENREC_ES_CA}" ]] || die "Missing Elasticsearch credentials or CA"
export OPENREC_ES_PASSWORD OPENREC_ES_CA
docker exec -d -e OPENREC_ES_PASSWORD -e OPENREC_ES_CA -e FEATURE_DELTA_SECONDS spark-master bash -lc \
  "echo \$\$ >${SPARK_PID_FILE}; exec /opt/spark/bin/spark-submit --class com.openrec.dp.spark.SparkFeatureJob --master spark://spark-master:7077 --total-executor-cores ${OPENREC_SPARK_TOTAL_EXECUTOR_CORES:-4} /tmp/openrec-data-processor.jar >${SPARK_LOG_FILE} 2>&1"
unset OPENREC_ES_PASSWORD OPENREC_ES_CA
for attempt in {1..30}; do
  if docker exec spark-master test -s "${SPARK_PID_FILE}"; then
    spark_pid="$(docker exec spark-master cat "${SPARK_PID_FILE}" | tr -d '\r')"
    docker exec spark-master kill -0 "${spark_pid}" 2>/dev/null && break
  fi
  sleep 1
done
docker exec spark-master kill -0 "${spark_pid:-0}" 2>/dev/null \
  || die "Spark data-processor failed; inspect docker exec spark-master cat ${SPARK_LOG_FILE}"

openrec_start_embedding
openrec_initialize
openrec_start_apps

# The daily DAGs read the same sample chosen for this dataset. No Redis cleanup is needed.
docker exec -i rec-console python - "${smoke_user}" "${smoke_scene}" "${smoke_item_query}" "${smoke_user_query}" <<'PYTHON'
import json
import os
import sys
from pathlib import Path

user, scene, item_query, user_query = sys.argv[1:]
path = Path(os.environ["DAG_CONFIG_DIR"]) / "probes.json"
temporary = path.with_suffix(".tmp")
temporary.write_text(json.dumps({
    target: {"userId": user, "scene": scene, "query": query}
    for target, query in [("item", item_query), ("user", user_query)] if user and scene and query
}))
temporary.replace(path)
PYTHON

openrec_configure_graph

if [[ -z "${OPENREC_REPLAY_EPOCH_SECONDS:-}" ]]; then
  "${SCRIPT_DIR}/verify/feature_parity.sh"
else
  note "Historical replay omits the live parity probe because it writes current-time events"
fi

if [[ "${OPENREC_FIXTURE_INPUT}" == true ]]; then
  run_airflow_dag "openrec_cluster_bootstrap" "openrec-start-$(date -u +%Y%m%dT%H%M%SZ)"
else
  openrec_wait_recommendation
  openrec_verify_custom_data cluster
fi

openrec_start_web --demo.exposure-mode=viewport

cat <<EOF

Cluster recommendation chain is ready after ${SECONDS}s.
Web Demo:    http://127.0.0.1:12345
API health:  http://127.0.0.1:13579/health
Rank health: http://127.0.0.1:8123/health
Console:     http://127.0.0.1:8095 (or http://<host>:8095)
Console API: http://127.0.0.1:8095/docs
Airflow UI:  http://127.0.0.1:8091
Spark UI:    http://127.0.0.1:8083
Flink UI:    http://127.0.0.1:8087
Stop apps:   ${DEPLOY_DIR}/stop.sh cluster
EOF
trap - ERR
