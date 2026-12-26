#!/usr/bin/env bash
set -Eeuo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORKSPACE="$(cd "${SCRIPT_DIR}/../.." && pwd)"
FIXTURE="${WORKSPACE}/rec-algorithm/algorithm/feature/definitions/event-feature-parity.json"
TMP_DIR="$(mktemp -d /tmp/openrec-feature-e2e.XXXXXX)"
trap 'rm -rf "${TMP_DIR}"' EXIT
PREFIX="parity_$(date -u +%s)_$RANDOM"

docker inspect -f '{{.State.Running}}' redis 2>/dev/null | grep -qx true || {
  echo "error: cluster Redis container is not running" >&2
  exit 1
}

python3 - "${FIXTURE}" "${TMP_DIR}/mutations.jsonl" "${TMP_DIR}/expected.json" "${PREFIX}" <<'PY'
import json, pathlib, sys, time
fixture=json.loads(pathlib.Path(sys.argv[1]).read_text()); prefix=sys.argv[4]
# The live adapter uses wall time and hides future events. Keep the latest click
# visible, move the 1d and 30d boundaries inside their windows for delivery lag,
# and leave the deliberately future click far enough ahead to test exclusion.
# The fixed-clock parity tests exercise the exact inclusive boundaries.
anchor=int(time.time())
def shifted_time(timestamp):
    age=fixture["as_of_time"] - int(timestamp)
    if age < 0:
        return anchor + 3600
    return anchor - max(0, age - 120)
mutation_base=int(time.time() * 1000)
mutations=[]
for i,event in enumerate(fixture["events"]):
    value=dict(event)
    if value["time"] == "invalid": continue
    event_id=value.pop("event_id", f"{value['trace_id']}_{value['type']}_{value['time']}")
    operation=value.pop("operation", "INSERT")
    occurred_at=mutation_base + value.pop("occurred_at", i + 1)
    value["time"]=str(shifted_time(value["time"]))
    value.update(eventId=f"{prefix}_{event_id}",
                 userId=f"{prefix}_{value.pop('user_id')}",
                 itemId=f"{prefix}_{value.pop('item_id')}", traceId=value.pop("trace_id"),
                 extFields={})
    envelope={"schemaVersion":1,"entityType":"event","operation":operation,
              "occurredAt":occurred_at,"data":value}
    mutations.append(f"{value['userId']}\t{json.dumps(envelope, separators=(',', ':'))}")
pathlib.Path(sys.argv[2]).write_text("\n".join(mutations) + "\n")
def shifted(values):
    result=dict(values)
    for field in ("event_first_time", "event_last_time"):
        result[field]=shifted_time(values[field])
    # Just before UTC midnight the shifted buy can share the click's UTC day.
    if values["event_active_days"] > 1 and shifted_time(fixture["as_of_time"] - 86400)//86400 == anchor//86400:
        result["event_active_days"] -= 1
    return result
expected={f"feature:user:{{{prefix}_u1}}": shifted(fixture["expected_user"])}
expected.update({f"feature:item:{{{prefix}_{key}}}": shifted(value)
                 for key,value in fixture["expected_items"].items()})
pathlib.Path(sys.argv[3]).write_text(json.dumps(expected))
PY

docker exec -i kafka-1 kafka-console-producer.sh --bootstrap-server kafka-1:9092 --topic event \
  --property parse.key=true --property key.separator=$'\t' < "${TMP_DIR}/mutations.jsonl"

for attempt in {1..60}; do
  ready=true
  while IFS= read -r key; do
    docker exec redis redis-cli EXISTS "${key}" | grep -qx 1 || ready=false
  done < <(python3 -c 'import json,sys; print(*json.load(open(sys.argv[1])),sep="\n")' "${TMP_DIR}/expected.json")
  [[ "${ready}" == true ]] && break
  [[ "${attempt}" -lt 60 ]] || { echo "feature parity Redis snapshots timed out" >&2; exit 1; }
  sleep 1
done

python3 - "${TMP_DIR}/expected.json" <<'PY'
import json, subprocess, sys
expected=json.load(open(sys.argv[1]))
for key, values in expected.items():
    raw=subprocess.check_output(["docker","exec","redis","redis-cli","--raw","GET",key])
    snapshot=json.loads(raw); actual=snapshot["features"]
    for name,value in values.items():
        if name == "event_recency_seconds":
            value=max(0, snapshot["asOfTime"] - values["event_last_time"])
        assert actual.get(name) == value, (key,name,value,actual.get(name))
    # Online window refresh depends on these buckets, not just the snapshot values.
    # Check their serialization and mutation retraction against the fixture windows.
    buckets=snapshot.get("recentEventStats")
    assert isinstance(buckets,dict) and buckets, (key,"missing recentEventStats")
    now=snapshot["asOfTime"]
    def aggregate(seconds, field):
        return sum(bucket.get(field,0) for timestamp,bucket in buckets.items()
                   if now-seconds <= int(timestamp) <= now)
    for suffix,seconds in (("1d",86400),("7d",604800),("30d",2592000)):
        name="event_count_"+suffix
        assert aggregate(seconds,"count") == values[name], (key,name,buckets)
    for suffix,seconds in (("5m",300),("1h",3600),("24h",86400)):
        for name,field in (("event_expose_count_","count:expose"),
                           ("event_value_sum_","value_sum")):
            assert aggregate(seconds,field) == values[name+suffix], (key,name+suffix,buckets)
print("Kafka -> data-processor -> Redis feature parity and online refresh buckets passed")
PY
