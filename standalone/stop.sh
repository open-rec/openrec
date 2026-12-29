#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
STATE_DIR="${SCRIPT_DIR}/.runtime"

stop_app() {
  local name="$1" pid_file="$2"
  shift 2
  [[ -f "${pid_file}" ]] || return 0
  local pid
  pid="$(cat "${pid_file}")"
  if [[ "${pid}" =~ ^[0-9]+$ ]] && kill -0 "${pid}" 2>/dev/null; then
    if tr '\0' ' ' <"/proc/${pid}/cmdline" | grep -Fq "$@"; then
      kill "${pid}"
      echo "stopped ${name} (pid ${pid})"
    else
      echo "skipped ${name}: pid ${pid} now belongs to another process" >&2
    fi
  fi
  rm -f "${pid_file}"
}

stop_app "Web Demo" "${STATE_DIR}/web.pid" \
  -e "rec-example-web-0.2.6.jar" -e "rec-example-web-0.2.5.jar" -e "rec-example-web-0.2.4.jar" -e "rec-example-web-0.2.3.jar"
# Compatibility cleanup for examples started before rec-server moved to Compose.
stop_app "legacy rec-server" "${STATE_DIR}/rec-server.pid" "rec-server-0.2.3.jar"

if [[ -n "$(docker compose -f "${SCRIPT_DIR}/docker-compose.yml" ps -aq 2>/dev/null)" ]]; then
  docker compose -f "${SCRIPT_DIR}/docker-compose.yml" down
else
  echo "standalone Compose services are not running"
fi

if [[ "${1:-}" == "--with-storage" ]]; then
  "${SCRIPT_DIR}/../platform/platform.sh" standalone down
fi
