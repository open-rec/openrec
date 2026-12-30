#!/usr/bin/env bash
# Preserve the exit status and include failed stages in the Actions summary.
set -euo pipefail
SECONDS=0
label="$1"
shift
status=0
"$@" || status=$?
printf -- '- %s took %ss (exit %s)\n' "$label" "$SECONDS" "$status" | tee -a "${GITHUB_STEP_SUMMARY:-/dev/null}"
exit "$status"
