#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODE=standalone
source "${SCRIPT_DIR}/../common/startup.sh"

for argument in "$@"; do
  case "${argument}" in
    --local) export OPENREC_LOCAL=true ;;
    --reuse-images) export OPENREC_REUSE_IMAGES=true ;;
    -h|--help) echo "Usage: ${0##*/} [--local] [--reuse-images]"; exit 0 ;;
    *) echo "error: unknown option: ${argument}" >&2; exit 2 ;;
  esac
done

note "Checking prerequisites for $MODE"
openrec_check_tools
source "${SCRIPT_DIR}/init.sh"
openrec_lock_startup
openrec_check_web_pid
openrec_prepare_images

# Standalone supports switching directly from Cluster. Never stop the shared platform.
if [[ "$running_containers" == *"|openrec-cluster-apps|"* ]] ||
    openrec_web_running "${DEPLOY_DIR}/cluster/.runtime/web.pid"; then
  note "Switching from cluster applications to standalone (keeping shared platform services)"
  "${DEPLOY_DIR}/cluster/stop.sh" --keep-platform
  openrec_read_containers
fi
openrec_check_ports
openrec_prepare_build
openrec_prepare_init

# Pass the same CPU list to the infrastructure and application Compose projects.
# An explicitly empty list keeps Docker's normal scheduling even on a large host.
if [[ -z "${OPENREC_STANDALONE_CPUSET+x}" ]]; then
  OPENREC_STANDALONE_CPUSET="$(python3 "${WORKSPACE}/openrec/scripts/runtime/service-cpus.py")"
fi
export OPENREC_STANDALONE_CPUSET
if [[ -n "$OPENREC_STANDALONE_CPUSET" ]]; then
  note "Standalone rec-server and Elasticsearch CPUs: $OPENREC_STANDALONE_CPUSET"
fi

note "Starting standalone Redis and Elasticsearch"
"${SCRIPT_DIR}/../platform/platform.sh" standalone up
"${SCRIPT_DIR}/../platform/platform.sh" standalone smoke

openrec_build_java
openrec_start_embedding
openrec_initialize
openrec_start_apps
wait_for_url "rec-server" http://127.0.0.1:13579/health
wait_for_url "rec-console" http://127.0.0.1:8095/health
note "rec-server process is healthy; recommendation warmup is pending"
note "rec-console is ready: http://127.0.0.1:8095"

note "Verifying the complete standalone recommendation chain"
openrec_configure_graph
openrec_wait_recommendation
note "rec-server recommendation is ready: http://127.0.0.1:13579"
if [[ "${OPENREC_FIXTURE_INPUT}" == true ]]; then
  source "${SCRIPT_DIR}/verify.sh"
else
  openrec_verify_custom_data standalone
fi

openrec_start_web

cat <<EOF

Standalone recommendation chain is ready after ${SECONDS}s.
Web Demo:  http://127.0.0.1:12345
Rec Server: http://127.0.0.1:13579
Console:    http://127.0.0.1:8095
API health: http://127.0.0.1:13579/health
Stop apps:  ${DEPLOY_DIR}/stop.sh standalone
EOF
