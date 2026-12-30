#!/usr/bin/env bash
# The tag publisher and the packaged launcher must agree on the complete image set.
openrec_image_names() {
  local version
  version="v$(cat "$1/VERSION")"
  local registry=ghcr.io/open-rec/openrec
  if [[ "$version" == *-dev ]]; then registry=localhost/open-rec/openrec; fi
  export IMAGE_PREFIX="${OPENREC_REGISTRY:-$registry}"
  export PLATFORM_IMAGE_TAG="$version"
  export OPENREC_SERVER_IMAGE="$IMAGE_PREFIX/rec-server:$version"
  export OPENREC_CONSOLE_IMAGE="$IMAGE_PREFIX/rec-console:$version"
  export OPENREC_ALGORITHM_IMAGE="$IMAGE_PREFIX/rec-algorithm:$version-cpu"
  export OPENREC_JRE_IMAGE="${OPENREC_JRE_IMAGE:-eclipse-temurin:21-jre-jammy}"
  export OPENREC_TRAINING_DEVICE=cpu SPARK_IMAGE="$IMAGE_PREFIX/spark:$version"
  if [[ "${OPENREC_GPU:-false}" == true ]]; then
    export MODEL_DEVICE=cuda OPENREC_RANK_IMAGE="$IMAGE_PREFIX/rank-engine:$version-gpu"
    export RANK_DOCKERFILE=docker/Dockerfile
  else
    export MODEL_DEVICE=cpu OPENREC_RANK_IMAGE="$IMAGE_PREFIX/rank-engine:$version-cpu"
    export RANK_DOCKERFILE=docker/Dockerfile.cpu
  fi
}
