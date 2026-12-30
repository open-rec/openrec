#!/usr/bin/env bash
# A stale PID file must not stop another checkout or an unrelated process.
openrec_stop_web() {
  local file="$STATE_DIR/web.pid" pid argument jar="" attempt
  [[ -f "$file" ]] || return 0
  pid="$(cat "$file")" || return 1
  if [[ "$pid" =~ ^[1-9][0-9]*$ ]] && kill -0 "$pid" 2>/dev/null; then
    while IFS= read -r -d '' argument; do
      if [[ "$argument" == "$BUILD_DIR/openrec/web/target/rec-example-web-"*.jar ]]; then
        jar="$argument"
      fi
    done < "/proc/$pid/cmdline"
    if [[ -z "$jar" ]]; then
      echo "Skipped stale Web Demo PID $pid. The process belongs to another application." >&2
    else
      kill "$pid" || return 1
      for attempt in {1..50}; do
        kill -0 "$pid" 2>/dev/null || break
        sleep .2
      done
      if kill -0 "$pid" 2>/dev/null; then
        echo "Web Demo PID $pid did not stop. Check $LOG_DIR/web.log." >&2
        return 1
      fi
      echo "Stopped Web Demo (pid $pid)"
    fi
  fi
  rm -f "$file" "$STATE_DIR/web.port"
}
