#!/usr/bin/env bash
# Run with sibling source trees and disposable, loopback-only services.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
workspace="$(cd "$here/../.." && pwd)"
mode="${1:-patch}"
case "$mode" in
  patch|http) shift || true ;;
  *) echo "Usage: $0 [patch [options] | http [catalog-size]]" >&2; exit 2 ;;
esac
image="${RANK_IMAGE:-openrec/rank-engine:latest}"
scratch="$(mktemp -d)"
mkdir "$scratch/data"
cleanup() {
  local service
  for service in client server redis; do
    if [[ -s "$scratch/$service.cid" ]]; then
      docker rm -fv "$(cat "$scratch/$service.cid")" >/dev/null 2>&1 || true
    fi
  done
  rm -rf -- "$scratch"
}
trap cleanup EXIT
trap 'exit 130' INT TERM
owner="$(id -u):$(id -g)"
redis_cpu=()
rank_cpu=()
client_cpu=()
if [[ -n "${REDIS_CPUS:-}" ]]; then redis_cpu=(--cpuset-cpus "$REDIS_CPUS"); fi
if [[ -n "${RANK_CPUS:-}" ]]; then rank_cpu=(--cpuset-cpus "$RANK_CPUS"); fi
if [[ -n "${CLIENT_CPUS:-}" ]]; then client_cpu=(--cpuset-cpus "$CLIENT_CPUS"); fi

docker run -d --network none --user "$owner" "${redis_cpu[@]}" --cidfile "$scratch/redis.cid" \
  -v "$scratch/data:/work" --entrypoint redis-server "${REDIS_IMAGE:-redis:7.2-alpine}" \
  --bind 127.0.0.1 --unixsocket /work/redis.sock --save '' --appendonly no >/dev/null
redis_id="$(cat "$scratch/redis.cid")"
common=(--network "container:$redis_id" --user "$owner" -w /app
  -e HOME=/tmp -e USER=openrec -e PYTHONDONTWRITEBYTECODE=1 -e PYTHONHASHSEED=19
  -e OMP_NUM_THREADS=1 -e MKL_NUM_THREADS=1 -e OPENBLAS_NUM_THREADS=1
  -e PYTHONPATH=/app:/code:/bench
  -v "$here/features:/bench:ro" -v "$workspace/rank-engine:/app:ro"
  -v "$workspace/rec-algorithm:/code:ro")
if [[ "$mode" == patch ]]; then
  docker run --rm "${common[@]}" "${rank_cpu[@]}" -v "$scratch/data:/work:ro" \
    --entrypoint python3 "$image" /bench/feature_refresh.py --redis-socket /work/redis.sock "$@"
else
  size="${1:-1000000}"
  docker run --rm "${common[@]}" "${client_cpu[@]}" -v "$scratch/data:/work" \
    --entrypoint python3 "$image" /bench/feature_http.py seed "$size"
  docker run -d "${common[@]}" "${rank_cpu[@]}" --cidfile "$scratch/server.cid" \
    -v "$scratch/data:/work:ro" -e MODEL_TYPE=fm -e MODEL_DEVICE=cpu -e MODEL_REQUIRED=true \
    -e MODEL_PATH=/work/fm.pth -e MODEL_FEATURE_PATH=/work/fm.features.json \
    -e MODEL_ROOT=/tmp/models -e REDIS_HOST=127.0.0.1 -e RANK_HOST=127.0.0.1 \
    -e FEATURE_DELTA_SECONDS=0.25 -e FEATURE_REFRESH_SECONDS=300 \
    --entrypoint bash "$image" start.sh >/dev/null
  docker run --rm "${common[@]}" "${client_cpu[@]}" --cidfile "$scratch/client.cid" \
    --entrypoint python3 "$image" /bench/feature_http.py measure "$size" || {
      docker logs --tail 12 "$(cat "$scratch/server.cid")" >&2
      exit 1
    }
fi
