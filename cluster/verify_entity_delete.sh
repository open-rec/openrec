#!/usr/bin/env bash
set -Eeuo pipefail

SUFFIX="$(date -u +%Y%m%dT%H%M%SZ)"
USER_ID="delete_accept_user_${SUFFIX}"
ITEM_ID="delete_accept_item_${SUFFIX}"
SCENE="delete_accept_${SUFFIX}"
TODAY="$(date -u +%F)"
NOW="$(date -u +%s)"

note() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }
die() { echo "error: $*" >&2; exit 1; }
push() {
  local type="$1" payload="$2" response
  response="$(curl --noproxy '*' -fsS -H 'Content-Type: application/json' \
    --data "${payload}" "http://127.0.0.1:13579/api/push/${type}")"
  python3 -c 'import json,sys; x=json.load(sys.stdin); assert x.get("status") is True, x' \
    <<<"${response}" || die "${type} push failed: ${response}"
}
redis_exists() { docker exec redis redis-cli EXISTS "$1" | tr -d '\r'; }

new_board_has_item() {
  curl --noproxy '*' -fsS -H "X-OpenRec-Token: ${SERVING_GRAPH_TOKEN:-openrec-serving-graph-token-change-me}" \
    "http://127.0.0.1:13579/internal/serving-graph/recall/new?scene=${SCENE}&size=10" \
    | python3 -c 'import json,sys
rows = json.load(sys.stdin)["data"]
assert isinstance(rows, list)
print(int(any(row["id"] == sys.argv[1] for row in rows)))' "${ITEM_ID}"
}

note "Insert deterministic user and item"
started=$(date +%s%3N)
push user "{\"requestId\":\"${SUFFIX}-user-insert\",\"body\":{\"cmd\":\"INSERT\",\"data\":[{\"id\":\"${USER_ID}\",\"name\":\"delete acceptance\",\"registerTime\":\"${NOW}\"}]}}"
push item "{\"requestId\":\"${SUFFIX}-item-insert\",\"body\":{\"cmd\":\"INSERT\",\"data\":[{\"id\":\"${ITEM_ID}\",\"scene\":\"${SCENE}\",\"title\":\"delete acceptance\",\"pubTime\":\"${NOW}\",\"modifyTime\":\"${NOW}\",\"status\":1}]}}"

for attempt in {1..60}; do
  [[ "$(redis_exists "user:{${USER_ID}}")" == 1 && "$(redis_exists "item:{${ITEM_ID}}")" == 1 \
      && "$(new_board_has_item)" == 1 ]] && break
  [[ "${attempt}" -lt 60 ]] || die "insert projection did not reach Redis and the ES New board within 60 seconds"
  sleep 1
done

note "Insert visible in $(( $(date +%s%3N) - started )) ms including polling"
note "Delete with ID-only v1 mutations"
started=$(date +%s%3N)
push user "{\"requestId\":\"${SUFFIX}-user-delete\",\"body\":{\"cmd\":\"DELETE\",\"data\":[{\"id\":\"${USER_ID}\"}]}}"
push item "{\"requestId\":\"${SUFFIX}-item-delete\",\"body\":{\"cmd\":\"DELETE\",\"data\":[{\"id\":\"${ITEM_ID}\"}]}}"

for attempt in {1..60}; do
  if [[ "$(redis_exists "user:{${USER_ID}}")" == 0 \
      && "$(redis_exists "item:{${ITEM_ID}}")" == 0 \
      && "$(new_board_has_item)" == 0 ]]; then
    break
  fi
  [[ "${attempt}" -lt 60 ]] || die "delete projection did not reach Redis and the ES New board within 60 seconds"
  sleep 1
done

note "Delete visible in $(( $(date +%s%3N) - started )) ms including polling"
note "Verify immutable Hive tombstones"
for type in user item; do
  id_var="${USER_ID}"; [[ "${type}" == item ]] && id_var="${ITEM_ID}"
  found=false
  for attempt in {1..60}; do
    # Consume the complete stream: grep -q can SIGPIPE upstream under pipefail.
    if docker exec namenode hdfs dfs -cat "/openrec/hive/${type}/dt=${TODAY}/*" 2>/dev/null \
        | grep -F "\"operation\":\"DELETE\"" | grep -F "\"id\":\"${id_var}\"" >/dev/null; then
      found=true; break
    fi
    sleep 1
  done
  [[ "${found}" == true ]] || die "${type} DELETE tombstone was not persisted to HDFS"
done

cat <<EOF

Entity delete acceptance passed.
User: ${USER_ID}
Item: ${ITEM_ID}
Verified: v1 Kafka mutation -> Redis entity and Elasticsearch New board cleanup -> immutable Hive tombstone
EOF
