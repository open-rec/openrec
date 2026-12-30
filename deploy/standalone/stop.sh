#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/../common/environment.sh"
source "${SCRIPT_DIR}/../common/stop-web.sh"

if (( $# > 1 )); then echo "Usage: $0 [--with-storage]" >&2; exit 2; fi
case "${1:-}" in
  ""|--with-storage) ;;
  -h|--help) echo "Usage: $0 [--with-storage]"; exit 0 ;;
  *) echo "Usage: $0 [--with-storage]" >&2; exit 2 ;;
esac

openrec_stop_web

if [[ -n "$(docker compose -f "${SCRIPT_DIR}/docker-compose.yml" ps -aq 2>/dev/null)" ]]; then
  docker compose -f "${SCRIPT_DIR}/docker-compose.yml" down
else
  echo "standalone Compose services are not running"
fi

if [[ "${1:-}" == "--with-storage" ]]; then
  "${SCRIPT_DIR}/../platform/platform.sh" standalone down
fi
