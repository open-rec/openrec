#!/usr/bin/env bash
set -Eeuo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORKSPACE="$(cd "${SCRIPT_DIR}/../../.." && pwd)"
DATA_DIR="${OPENREC_DATA_DIR:-${WORKSPACE}/openrec/data/test}"
MODEL_ROOT="${OPENREC_MODEL_ROOT:-${WORKSPACE}/openrec/model}"
BUILD_OUTPUT=""
training=(--epochs "${OPENREC_DEFAULT_MODEL_EPOCHS:-8}"
          --event-time "${OPENREC_DEFAULT_EVENT_TIME:-absolute}"
          --factor-dim "${OPENREC_DEFAULT_FM_FACTORS:-8}"
          --min-auc "${OPENREC_DEFAULT_MIN_AUC:-0.70}")

# Reject invalid raw inputs before building images or publishing any artifacts.
python3 "${SCRIPT_DIR}/init-input.py" --data "${DATA_DIR}" >/dev/null

python3 "${WORKSPACE}/openrec/model/feature/catalog/publish_catalog.py" --check

cleanup() {
  if [[ -n "${BUILD_OUTPUT}" && -d "${BUILD_OUTPUT}" ]]; then
    rm -rf -- "${BUILD_OUTPUT}"
  fi
}
trap cleanup EXIT

if PYTHONPATH="${WORKSPACE}/rec-algorithm" python3 \
    "${WORKSPACE}/rec-algorithm/tool/check_default_artifacts.py" \
    --data "${DATA_DIR}" --model-root "${MODEL_ROOT}" --check-training "${training[@]}"; then
  echo "model artifacts match the current raw data; reusing ${MODEL_ROOT}"
  exit 0
fi

if [[ "${1:-}" == --check-only || "${OPENREC_BUNDLE:-false}" == true ]]; then
  echo "error: sample artifacts do not match. Extract a clean workspace or use the source build for custom data." >&2
  exit 1
fi

echo "model artifacts are missing or stale; rebuilding from ${DATA_DIR}"
if ! docker image inspect openrec/rank-engine:latest >/dev/null 2>&1; then
  if [[ "${OPENREC_REUSE_IMAGES:-false}" == true ]]; then
    echo "error: local openrec/rank-engine:latest image is required to generate artifacts" >&2
    exit 1
  fi
  docker compose -f "${WORKSPACE}/rank-engine/docker-compose.cluster.yml" build rank-engine
fi

# Do not let the container write directly into a Git checkout. GitHub-hosted runners and Docker
# user-namespace mappings can expose the bind mount with an owner different from the container's
# requested uid. A disposable, explicitly writable directory avoids that mismatch; the host then
# publishes the validated files as its own user.
BUILD_OUTPUT="$(mktemp -d "${WORKSPACE}/.openrec-model-build.XXXXXX")"
chmod 0777 "${BUILD_OUTPUT}"
# Seed only the prior manifest and recall tables. The builder verifies their raw-input hashes before
# reuse, while rank artifacts are always rebuilt when the feature catalog is stale.
if [[ -f "${MODEL_ROOT}/default.manifest.json" && -d "${MODEL_ROOT}/recall" ]]; then
  mkdir -p "${BUILD_OUTPUT}/recall"
  rsync -a "${MODEL_ROOT}/default.manifest.json" "${BUILD_OUTPUT}/default.manifest.json"
  rsync -a "${MODEL_ROOT}/recall/" "${BUILD_OUTPUT}/recall/"
fi
# The host UID may have no passwd entry in the image. Torch imports Dynamo even for Adam
# initialization, so give Inductor a writable cache without its getpass.getuser() fallback.
# Keep the cache inside the disposable container, outside the published artifact bundle.
docker run --rm --user "$(id -u):$(id -g)" --entrypoint python \
  -e PYTHONPATH=/openrec-algorithm -e PYTHONHASHSEED=42 -e OMP_NUM_THREADS=2 -e OPENBLAS_NUM_THREADS=1 \
  -e OPENREC_REPLAY_EPOCH_SECONDS -e TORCHINDUCTOR_CACHE_DIR=/tmp/openrec-torchinductor \
  -v "${WORKSPACE}/rec-algorithm:/openrec-algorithm:ro" \
  -v "${DATA_DIR}:/openrec-input:ro" \
  -v "${BUILD_OUTPUT}:/openrec-output" \
  openrec/rank-engine:latest -m tool.build_default_artifacts \
  --data /openrec-input --model-root /openrec-output \
  "${training[@]}"

PYTHONPATH="${WORKSPACE}/rec-algorithm" python3 \
  "${WORKSPACE}/rec-algorithm/tool/check_default_artifacts.py" \
  --data "${DATA_DIR}" --model-root "${BUILD_OUTPUT}" --check-training "${training[@]}"

mkdir -p "${MODEL_ROOT}/rank" "${MODEL_ROOT}/recall"
rsync -a "${BUILD_OUTPUT}/rank/" "${MODEL_ROOT}/rank/"
rsync -a "${BUILD_OUTPUT}/recall/" "${MODEL_ROOT}/recall/"
rsync -a "${BUILD_OUTPUT}/default.manifest.json" "${MODEL_ROOT}/default.manifest.json"

# Build version 9 binds the bundle manifest, every fitted space, and every model manifest to the
# canonical catalog hash. Catalog-only rebuilds preserve validated recall outputs.
# Remove only
# the two retired generated directories; feature/catalog is reviewed source metadata and remains.
for retired in "${MODEL_ROOT}/feature/item" "${MODEL_ROOT}/feature/user"; do
  if [[ -d "${retired}" ]]; then
    rm -rf -- "${retired}"
  fi
done

PYTHONPATH="${WORKSPACE}/rec-algorithm" python3 \
  "${WORKSPACE}/rec-algorithm/tool/check_default_artifacts.py" \
  --data "${DATA_DIR}" --model-root "${MODEL_ROOT}"
echo "model artifacts rebuilt and validated: ${MODEL_ROOT}"
