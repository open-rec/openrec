#!/usr/bin/env bash
# Select a known launcher and let that launcher validate mode-specific options.
openrec_command() {
  local action="$1" mode="${2:-}" directory
  directory="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
  case "$mode" in
    standalone|cluster)
      shift 2
      exec "$directory/$mode/$action.sh" "$@"
      ;;
    -h|--help) printf 'Usage: %s/%s.sh standalone|cluster [options]\n' "$directory" "$action" ;;
    *) printf 'Usage: %s/%s.sh standalone|cluster [options]\n' "$directory" "$action" >&2; exit 2 ;;
  esac
}
