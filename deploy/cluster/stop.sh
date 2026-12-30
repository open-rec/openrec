#!/usr/bin/env bash
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/../common/environment.sh"
source "${SCRIPT_DIR}/../common/stop-web.sh"
SPARK_PID_FILE="/tmp/openrec-data-processor.pid"
KEEP_PLATFORM=false
FAILED=0

if (( $# > 1 )); then echo "Usage: $0 [--keep-platform]" >&2; exit 2; fi
case "${1:-}" in
  -h|--help) echo "Usage: $0 [--keep-platform]"; exit 0 ;;
  "") ;;
  --keep-platform) KEEP_PLATFORM=true ;;
  *) echo "usage: $0 [--keep-platform]" >&2; exit 2 ;;
esac

warn() { echo "warning: $*" >&2; FAILED=1; }

openrec_stop_web || warn "could not stop Web Demo"

if docker ps --format '{{.Names}}' 2>/dev/null | grep -Fxq spark-master \
    && docker exec spark-master test -f "${SPARK_PID_FILE}" 2>/dev/null; then
  spark_pid="$(docker exec spark-master cat "${SPARK_PID_FILE}" 2>/dev/null | tr -d '\r')"
  if [[ "${spark_pid}" =~ ^[0-9]+$ ]] \
      && docker exec spark-master kill -0 "${spark_pid}" 2>/dev/null; then
    docker exec spark-master kill "${spark_pid}" 2>/dev/null \
      || warn "could not stop Spark data-processor (container pid ${spark_pid})"
    echo "stopped Spark data-processor (container pid ${spark_pid})"
  fi
  docker exec spark-master rm -f "${SPARK_PID_FILE}" 2>/dev/null \
    || warn "could not remove Spark PID file"
fi

if docker ps -a --filter label=com.docker.compose.project=openrec-cluster-apps \
    --filter label=com.docker.compose.service=openrec-gateway -q | grep -q .; then
  python3 "${SCRIPT_DIR}/ha/compose.py" down
else
  docker compose -f "${SCRIPT_DIR}/docker-compose.yml" down
fi \
  || warn "could not stop cluster business services"

if [[ "${KEEP_PLATFORM}" == false ]]; then
  "${SCRIPT_DIR}/../platform/platform.sh" cluster down \
    || warn "could not stop the cluster platform"
fi

if [[ "${FAILED}" -ne 0 ]]; then
  echo "OpenRec stop completed with warnings" >&2
  exit 1
fi
echo "OpenRec cluster services stopped"
