#!/usr/bin/env bash
# Sourced by the standalone and cluster launchers. No startup work before option parsing.
source "${SCRIPT_DIR}/../common/environment.sh"
source "${DEPLOY_DIR}/common/build.sh"
note() { printf '\n\033[1m==> [%ss] %s\033[0m\n' "$SECONDS" "$*"; }
die() { echo "error: $*" >&2; return 1; }

source "$DEPLOY_DIR/common/preflight.sh"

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
  if [[ -s "${pid_file%.pid}.cid" ]]; then
    local id
    id="$(cat "${pid_file%.pid}.cid")"
    [[ "$id" =~ ^[a-f0-9]{64}$ && "$(docker inspect -f '{{.State.Running}}' "$id" 2>/dev/null)" == true ]] && return 0
  fi
  [[ -f "$pid_file" ]] || return 1
  pid="$(cat "$pid_file")" || return 1
  [[ "$pid" =~ ^[1-9][0-9]*$ ]] && kill -0 "$pid" 2>/dev/null
}

openrec_check_web_pid() {
  local file="${STATE_DIR}/web.pid"
  if openrec_web_running "$file"; then
    die "${MODE} Web Demo is still active. Check ${file} or run ${SCRIPT_DIR}/stop.sh before restarting."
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
        die "${service} port ${port} is already published by Cluster container ${container}. Check http://127.0.0.1:13579/ready or run ${DEPLOY_DIR}/stop.sh cluster --keep-platform before restarting." ;;
      openrec-standalone-apps)
        die "${service} port ${port} is published by Standalone container ${container}. Run ${DEPLOY_DIR}/stop.sh standalone before starting ${MODE}." ;;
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

openrec_start_embedding() {
  [[ "${EMBEDDING_ENABLED:-false}" == true ]] || return 0
  local attempt platform="${DEPLOY_DIR}/platform/platform.sh"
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
    local -a files=(-f "$SCRIPT_DIR/docker-compose.yml")
    if [[ "${OPENREC_GPU:-false}" == true ]]; then files+=(-f "$SCRIPT_DIR/gpu.yml"); fi
    docker compose "${files[@]}" "$@"
  fi
}

openrec_prepare_images() {
  [[ "$OPENREC_BUNDLE" == true ]] || return 0
  note "Checking third-party runtime images"
  python3 "$OPENREC_ROOT/scripts/runtime/doctor.py" "$MODE" --fetch
  # Always check the bundled sources, even when a same-name image exists.
  # The Cluster training image uses the local Spark image as its base.
  note "Building $MODE infrastructure from workspace sources"
  "$DEPLOY_DIR/platform/platform.sh" "$MODE" build
  note "Building $MODE applications from workspace sources"
  openrec_compose_apps build
}

openrec_start_apps() {
  local -a options=()
  note "Starting ${MODE} application containers"
  if [[ "$OPENREC_BUNDLE" == true ]]; then
    openrec_compose_apps up -d --no-build --pull never --wait --wait-timeout 300
  elif [[ "${OPENREC_REUSE_IMAGES:-false}" == true ]]; then
    source "${DEPLOY_DIR}/common/local-source.sh"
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
  if [[ "$OPENREC_BUNDLE" == true ]]; then
    docker run -d --pull never --network host --user "$(id -u):$(id -g)" \
      --label "openrec.web=$STATE_DIR" -e SERVING_GRAPH_TOKEN -e DEMO_EXPOSURE_MODE \
      -v "$DEPLOY_DIR/bundle:/jars:ro" "$OPENREC_JRE_IMAGE" java -jar /jars/web.jar \
      --server.port=12345 "$@" >"$STATE_DIR/web.cid"
    note "Web Demo logs: docker logs $(cat "$STATE_DIR/web.cid")"
    wait_for_url "Web Demo" http://127.0.0.1:12345/ "$attempts"
    return
  fi
  "${launch[@]}" "${JAVA}" -jar "${BUILD_DIR}/openrec/web/target/rec-example-web-0.2.8.jar" \
    --server.port=12345 "$@" 9>&- </dev/null >"${LOG_DIR}/web.log" 2>&1 &
  pid=$!
  echo "$pid" >"${STATE_DIR}/web.pid"
  note "Web Demo started (pid $pid, log ${LOG_DIR}/web.log)"
  wait_for_url "Web Demo" http://127.0.0.1:12345/ "$attempts"
  if [[ "$MODE" == standalone ]]; then echo 12345 >"${STATE_DIR}/web.port"; fi
}
