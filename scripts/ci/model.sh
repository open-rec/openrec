#!/usr/bin/env bash
# Restore only a matching model archive. Check its contents again before packaging.
set -euo pipefail
cd "$(dirname "$0")/../.."
model="dist/openrec-model-$(cat VERSION).zip"
check() {
  python3 model/bundle.py --model-root "$stage" install "$model" &&
    OPENREC_MODEL_ROOT="$stage" ./init/tools/ensure-model-artifacts.sh --check-only
}
temporary="$(mktemp -d)"
stage="$temporary/cached"
trap 'rm -rf "$temporary"' EXIT
python3 model/feature/catalog/publish_catalog.py --check
if [[ -f "$model" ]] && check; then
  echo "Validated cached CPU model"
  exit 0
fi
export OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 PYTHONHASHSEED=42
python3 -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.10.0+cpu
python3 -m pip install -r ../rank-engine/requirements/common.txt jieba==0.42.1
PYTHONPATH=../rec-algorithm python3 -m tool.build_default_artifacts \
  --data data/test --model-root model --epochs 8 --factor-dim 8 --min-auc 0.70
python3 model/bundle.py pack
stage="$temporary/rebuilt"
check
