#!/usr/bin/env bash
# Build application jars in a mode-specific isolated workspace.
openrec_prepare_build() {
  if [[ "${OPENREC_BUNDLE:-false}" == true ]]; then mkdir -p "$LOG_DIR"; return; fi
  source "${OPENREC_ROOT}/scripts/lib/maven-repository.sh"
  openrec_setup_maven_repository
  MVN_ARGS=()
  if [[ -n "${OPENREC_MAVEN_REPO:-}" ]]; then
    MVN_ARGS+=("-Dmaven.repo.local=${OPENREC_MAVEN_REPO}")
  fi
  mkdir -p "${LOG_DIR}"
}

openrec_build_java() {
  if [[ "${OPENREC_BUNDLE:-false}" == true ]]; then note "Using prebuilt Java artifacts"; return; fi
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
