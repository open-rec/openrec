#!/usr/bin/env bash
set -euo pipefail
usage() { echo "Usage: $0 standalone|cluster [--local] [--gpu (cluster only)]"; }
MODE="${1:-}"
case "$MODE" in
  standalone|cluster) shift ;;
  --help|-h) usage; exit ;;
  *) usage >&2; exit 2 ;;
esac
for arg in "$@"; do
  case "$arg" in
    --local) export OPENREC_LOCAL=true ;;
    --gpu) [[ "$MODE" == cluster ]] || { usage >&2; exit 2; }; export OPENREC_GPU=true ;;
    *) usage >&2; exit 2 ;;
  esac
done
SCRIPT_DIR="$(cd "$(dirname "$0")/$MODE" && pwd -P)"
source "$SCRIPT_DIR/../common/startup.sh"
openrec_check_tools
echo "Ready for $MODE startup."
