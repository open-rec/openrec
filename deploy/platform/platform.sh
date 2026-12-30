#!/usr/bin/env bash
# Scope the application overrides to this process. The application stack has its own Compose file.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
base="$(cd "${here}/../../../bigdata-platform" && pwd)"
mode="${1:-}"
case "$mode" in
  standalone|cluster) shift ;;
  *) echo "Usage: $0 standalone|cluster COMMAND [COMPONENT ...]" >&2; exit 2 ;;
esac

if [[ "${OPENREC_LOCAL:-false}" == true ]]; then
  export APACHE_DIST_URL="${APACHE_DIST_URL:-https://mirrors.huaweicloud.com/apache}"
  # Mirror public runtime images only. Explicit environment overrides win.
  while IFS='=' read -r key image; do
    case "$key" in
      AIRFLOW_IMAGE|PROMETHEUS_IMAGE|GRAFANA_IMAGE|*_EXPORTER_IMAGE)
        [[ -n "${!key:-}" ]] || export "$key=m.daocloud.io/docker.io/$image" ;;
    esac
  done < "$base/.env"
fi
if [[ "${OPENREC_BUNDLE:-false}" == true ]]; then export OPENREC_REUSE_IMAGES=true; fi
export OPENREC_PLATFORM_DIR="$here"
export PLATFORM_MONITORING_MODE="$mode"
export ES_CLUSTER_NAME="${ES_CLUSTER_NAME:-openrec-es}"
export COMPOSE_PATH_SEPARATOR=:
export COMPOSE_FILE="$base/docker-compose.yml:$here/monitoring.yml"
if [[ "$mode" == cluster ]]; then
  COMPOSE_FILE+=":$here/cluster.yml"
  if [[ "${OPENREC_HA:-false}" == true ]]; then
    COMPOSE_FILE+=":$here/ha.yml"
  fi
  export AIRFLOW_DAGS_PATH="$here/../cluster/airflow/dags"
else
  COMPOSE_FILE+=":$here/standalone.yml"
fi

command="${1:-help}"
shift || true
case "$command" in
  build|up|smoke|down|pull|init)
    if [[ $# -eq 0 ]]; then set -- "$mode"; fi ;;
esac

"$base/platform.sh" "$command" "$@"
if [[ "$command" == smoke && "$mode" == cluster && "$1" == cluster ]]; then
  # Validate the application contract after the generic broker readiness check.
  docker exec kafka-1 kafka-topics.sh --bootstrap-server kafka-1:9092 \
    --describe --topic 'item|user|event|experiment' | python3 "$here/check_topics.py"
fi
