#!/usr/bin/env bash
# Sourced by the standalone and cluster launchers. No startup work before option parsing.
WORKSPACE="$(cd "${SCRIPT_DIR}/../.." && pwd)"
STATE_DIR="${SCRIPT_DIR}/.runtime"
LOG_DIR="${STATE_DIR}/logs"
BUILD_DIR="${STATE_DIR}/build"
OPENREC_ROOT="${WORKSPACE}/openrec"

note() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
die() { echo "error: $*" >&2; return 1; }

openrec_check_tools() {
  source "${OPENREC_ROOT}/scripts/lib/java.sh"
  openrec_setup_java
  MVN="$(command -v mvn || echo "${WORKSPACE}/.tools/apache-maven-3.9.9/bin/mvn")"
  [[ -x "${MVN}" ]] || die "Maven not found; install Maven 3.9+ or place it under .tools"
  command -v docker >/dev/null || die "Docker is required"
  docker compose version >/dev/null 2>&1 || die "Docker Compose v2 is required"
  command -v curl >/dev/null || die "curl is required"
  command -v rsync >/dev/null || die "rsync is required for the isolated Java build"
  command -v python3 >/dev/null || die "Python 3 is required"
}

openrec_read_containers() {
  running_containers="$(docker ps --format '{{.Names}}|{{.Label "com.docker.compose.project"}}|{{.Ports}}')"
}

openrec_lock_startup() {
  # Both modes own the same application ports. Do not switch modes during a build.
  if command -v flock >/dev/null 2>&1; then
    exec 9<"${OPENREC_ROOT}"
    flock -n 9 || die "Another OpenRec startup is already in progress in ${OPENREC_ROOT}."
  fi
  openrec_read_containers
}

openrec_web_running() {
  local pid_file="$1" pid
  [[ -f "$pid_file" ]] || return 1
  pid="$(cat "$pid_file")" || return 1
  [[ "$pid" =~ ^[1-9][0-9]*$ ]] && kill -0 "$pid" 2>/dev/null
}

openrec_check_web_pid() {
  local file="${STATE_DIR}/web.pid"
  if openrec_web_running "$file"; then
    die "${MODE} Web Demo PID $(cat "$file") is still active. Check ${file} or run ${SCRIPT_DIR}/stop.sh before restarting."
  fi
  if [[ -f "$file" ]]; then rm -f "$file"; fi
}

port_in_use() { (: </dev/tcp/127.0.0.1/"$1") >/dev/null 2>&1; }

assert_port_free() {
  local port="$1" service="$2" container project bindings tcp_mapping=":$1->[0-9]+/tcp"
  while IFS='|' read -r container project bindings; do
    [[ "${bindings}" =~ ${tcp_mapping} ]] || continue
    case "$project" in
      openrec-cluster-apps)
        die "${service} port ${port} is already published by Cluster container ${container}. Check http://127.0.0.1:13579/ready or run ${OPENREC_ROOT}/cluster/stop.sh --keep-platform before restarting." ;;
      openrec-standalone-apps)
        die "${service} port ${port} is published by Standalone container ${container}. Run ${OPENREC_ROOT}/standalone/stop.sh before starting ${MODE}." ;;
      *)
        die "${service} port ${port} is occupied by container ${container}. Free that port before starting ${MODE}." ;;
    esac
    return 1
  done <<<"${running_containers}"
  if port_in_use "$port"; then
    die "${service} port ${port} is occupied. Identify the listener with ss -lntp 'sport = :${port}' before starting ${MODE}."
  fi
}

openrec_check_ports() {
  assert_port_free 13579 rec-server
  assert_port_free 12345 "Web Demo"
  if [[ "$MODE" == cluster ]]; then assert_port_free 8123 rank-engine; fi
  assert_port_free 8095 rec-console
  if [[ "$running_containers" == *"|openrec-${MODE}-apps|"* ]]; then
    die "${MODE} applications are already running. Check docker compose -f ${SCRIPT_DIR}/docker-compose.yml ps before restarting."
  fi
}

openrec_prepare_build() {
  source "${OPENREC_ROOT}/scripts/lib/maven-repository.sh"
  openrec_setup_maven_repository
  MVN_ARGS=()
  if [[ -n "${OPENREC_MAVEN_REPO:-}" ]]; then
    MVN_ARGS+=("-Dmaven.repo.local=${OPENREC_MAVEN_REPO}")
  fi
  mkdir -p "${LOG_DIR}"
}

openrec_build_java() {
  local component
  local -a components=(rec-server sdk/java-client openrec/init openrec/web)
  if [[ "$MODE" == cluster ]]; then components+=(data-processor); fi
  note "Preparing isolated Java build workspaces"
  for component in "${components[@]}"; do
    mkdir -p "${BUILD_DIR}/${component}"
    rsync -a --delete --exclude .git --exclude target/ \
      "${WORKSPACE}/${component}/" "${BUILD_DIR}/${component}/"
  done
  note "Building Java components for ${MODE}"
  "${MVN}" "${MVN_ARGS[@]}" -f "${BUILD_DIR}/rec-server/pom.xml" -pl proto -am clean install -DskipTests
  "${MVN}" "${MVN_ARGS[@]}" -f "${BUILD_DIR}/sdk/java-client/pom.xml" clean install -DskipTests
  if [[ "$MODE" == cluster ]]; then
    "${MVN}" "${MVN_ARGS[@]}" -f "${BUILD_DIR}/data-processor/pom.xml" -pl spark -am clean package -DskipTests
  fi
  "${MVN}" "${MVN_ARGS[@]}" -f "${BUILD_DIR}/openrec/init/pom.xml" clean package -DskipTests
  "${MVN}" "${MVN_ARGS[@]}" -f "${BUILD_DIR}/openrec/web/pom.xml" clean package -DskipTests
}

openrec_start_embedding() {
  [[ "${EMBEDDING_ENABLED:-false}" == true ]] || return 0
  local attempt platform="${OPENREC_ROOT}/platform/platform.sh"
  note "Starting optional vLLM embedding infrastructure"
  if [[ "${OPENREC_REUSE_IMAGES:-false}" != true ]]; then
    "$platform" "$MODE" build vllm
  fi
  "$platform" "$MODE" up vllm
  for attempt in {1..60}; do
    if "$platform" "$MODE" smoke vllm; then
      python3 "${OPENREC_ROOT}/scripts/runtime/verify_embedding.py" \
        --items "${OPENREC_DATA_DIR}/item.csv" \
        --vectors "${OPENREC_MODEL_ROOT}/recall/item/item_title_emb.csv"
      return
    fi
    sleep 5
  done
  die "vLLM embedding service did not become ready"
}

openrec_compose_apps() {
  if [[ "$MODE" == cluster && "${OPENREC_HA:-false}" == true ]]; then
    python3 "${SCRIPT_DIR}/ha/compose.py" "$@"
  else
    docker compose -f "${SCRIPT_DIR}/docker-compose.yml" "$@"
  fi
}

openrec_start_apps() {
  local -a options=()
  note "Starting ${MODE} application containers"
  if [[ "${OPENREC_REUSE_IMAGES:-false}" == true ]]; then
    source "${OPENREC_ROOT}/scripts/lib/local-source.sh"
    openrec_start_local_source "$MODE"
  else
    if [[ "$MODE" == cluster ]]; then options+=(--wait-timeout 300); fi
    openrec_compose_apps up -d --build --wait "${options[@]}"
  fi
}

openrec_configure_graph() {
  if [[ -n "${OPENREC_GRAPH_NODE_TIMEOUT_MS:-}" ]]; then
    note "Configuring graph deadlines for functional acceptance"
    python3 "${OPENREC_ROOT}/scripts/runtime/configure-functional-graph.py" \
      --node-timeout-ms "${OPENREC_GRAPH_NODE_TIMEOUT_MS}"
  fi
}

openrec_wait_recommendation() {
  python3 "${OPENREC_ROOT}/scripts/runtime/wait-recommendation-ready.py" \
    --user-id "${smoke_user}" --scene "${smoke_scene}" \
    --item-query "${smoke_item_query}" --user-query "${smoke_user_query}" --target item --target user
}

wait_for_url() {
  local name="$1" url="$2" attempts="${3:-60}" i
  for ((i = 1; i <= attempts; i++)); do
    if curl --noproxy '*' -fsS "$url" >/dev/null 2>&1; then return 0; fi
    sleep 1
  done
  die "${name} did not become ready: ${url}"
}

openrec_start_web() {
  local attempts=60 pid
  local -a launch=(nohup)
  # Detach the Web Demo and close the startup lock before exec.
  if command -v setsid >/dev/null 2>&1; then launch+=(setsid); fi
  if [[ "$MODE" == cluster ]]; then attempts=90; fi
  port_in_use 12345 && die "Web Demo port 12345 is already occupied"
  "${launch[@]}" "${JAVA}" -jar "${BUILD_DIR}/openrec/web/target/rec-example-web-0.2.6.jar" \
    --server.port=12345 "$@" 9>&- </dev/null >"${LOG_DIR}/web.log" 2>&1 &
  pid=$!
  echo "$pid" >"${STATE_DIR}/web.pid"
  note "Web Demo started (pid $pid, log ${LOG_DIR}/web.log)"
  wait_for_url "Web Demo" http://127.0.0.1:12345/ "$attempts"
  if [[ "$MODE" == standalone ]]; then echo 12345 >"${STATE_DIR}/web.port"; fi
}
