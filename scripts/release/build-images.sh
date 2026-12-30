#!/usr/bin/env bash
# Build locally, or transfer a complete, commit-bound image group between CI jobs.
set -euo pipefail
root="$(cd "$(dirname "$0")/../.." && pwd -P)"
group="${1:?specify a release image group}"
action="${2:---build}"
if [[ "$group" == gpu ]]; then export OPENREC_GPU=true; else export OPENREC_GPU=false; fi
source "$root/deploy/common/images.sh"
openrec_image_names "$root"
plan=(python3 "$root/scripts/ci/image_plan.py" "$group")
if [[ "$action" == --plan ]]; then
  "${plan[@]}" --cache
  exit
fi
names="$("${plan[@]}" --names)"
mapfile -t images <<< "$names"
[[ -n "$names" ]]
case "$action" in
  --build|--push)
    "${plan[@]}" | docker buildx bake -f - --load ;;
  --save|--load|--promote)
    [[ "${GITHUB_SHA:-}" =~ ^[0-9a-f]{40}$ ]]
    dir="${3:?specify a directory for the image archives}"
    mkdir -p "$dir"
    cd "$dir"
    archive="$group-$GITHUB_SHA.tar.zst"
    if [[ "$action" == --save ]]; then
      docker image save "${images[@]}" | zstd -q -T2 -1 >"$archive"
      sha256sum "$archive" >"$archive.sha256"
    else
      sha256sum -c "$archive.sha256"
      zstd -qdc "$archive" | docker image load
    fi ;;
  *) echo "Unknown image action: $action" >&2; exit 2 ;;
esac
docker image inspect "${images[@]}" >/dev/null
if [[ "$action" == --promote || "$action" == --push ]]; then
  [[ "$PLATFORM_IMAGE_TAG" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ && "${GITHUB_REF:-}" == "refs/tags/$PLATFORM_IMAGE_TAG" ]]
  anon="$(mktemp -d)"
  trap 'rm -rf "$anon"' EXIT
  for image in "${images[@]}"; do docker push "$image"; done
  for image in "${images[@]}"; do
    docker --config "$anon" manifest inspect "$image" >/dev/null || {
      echo "error: $image must be publicly readable before publishing the workspace" >&2
      exit 1
    }
  done
fi
