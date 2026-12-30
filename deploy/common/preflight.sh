#!/usr/bin/env bash
# Resolve one set of options for both the read-only doctor and actual startup.
openrec_check_tools() {
  local errors=0 tool
  local -a required=(python3 docker curl realpath sha256sum)
  export PYTHONDONTWRITEBYTECODE=1 OPENREC_BUNDLE=false
  if [[ "${OPENREC_GPU:-false}" == true && ("$MODE" != cluster || "${OPENREC_HA:-false}" == true) ]]; then
    die "--gpu requires a single Cluster ranking instance"
    return 1
  fi
  if [[ "${OPENREC_LOCAL:-false}" == true ]]; then
    export CONSOLE_PIP_INDEX_URL="${CONSOLE_PIP_INDEX_URL:-https://pypi.tuna.tsinghua.edu.cn/simple}"
    export CONSOLE_NPM_REGISTRY="${CONSOLE_NPM_REGISTRY:-https://registry.npmmirror.com}"
  fi
  if [[ -d "$DEPLOY_DIR/bundle" ]]; then
    export OPENREC_BUNDLE=true
    source "$DEPLOY_DIR/common/images.sh"
    openrec_image_names "$OPENREC_ROOT"
    if [[ "${OPENREC_REUSE_IMAGES:-false}" == true || "${OPENREC_HA:-false}" == true ||
          "${EMBEDDING_ENABLED:-false}" == true || -n "${OPENREC_REPLAY_EPOCH_SECONDS:-}" ]]; then
      die "Use the source distribution for local builds, HA, embeddings or replay."
      return 1
    fi
  else
    required+=(rsync)
    source "$OPENREC_ROOT/scripts/lib/java.sh"
    openrec_setup_java || errors=1
    MVN="$(command -v mvn || echo "$WORKSPACE/.tools/apache-maven-3.9.9/bin/mvn")"
    if [[ ! -x "$MVN" ]]; then
      echo "error: install Maven 3.9+" >&2
      errors=1
    fi
  fi
  for tool in "${required[@]}"; do
    if ! command -v "$tool" >/dev/null; then echo "error: missing $tool" >&2; errors=1; fi
  done
  if command -v python3 >/dev/null; then
    python3 "$OPENREC_ROOT/scripts/runtime/doctor.py" "$MODE" || errors=1
  fi
  (( errors == 0 ))
}

openrec_fetch_images() {
  if [[ "$OPENREC_BUNDLE" == true ]]; then
    note "Checking cached images and downloading missing images"
    python3 "$OPENREC_ROOT/scripts/runtime/doctor.py" "$MODE" --fetch
  fi
}
