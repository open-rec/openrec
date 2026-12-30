#!/usr/bin/env bash
# Resolve paths independently of the caller's working directory.
DEPLOY_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
OPENREC_ROOT="$(dirname "$DEPLOY_DIR")"
WORKSPACE="$(dirname "$OPENREC_ROOT")"
STATE_DIR="${SCRIPT_DIR}/.runtime"
LOG_DIR="${STATE_DIR}/logs"
BUILD_DIR="${STATE_DIR}/build"
