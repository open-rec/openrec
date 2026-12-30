"""Check the topics used by the cluster ingestion jobs."""
import re
import sys


def check(lines):
    replicated = set()
    for line in lines:
        topic = re.search(r"\bTopic:\s+(\S+)", line)
        if topic and re.search(r"\bReplicationFactor:\s+3\b", line):
            replicated.add(topic.group(1))
    missing = {"item", "user", "event", "experiment"} - replicated
    if missing:
        raise SystemExit("missing Kafka topics or unexpected replication factor: " + ", ".join(sorted(missing)))


if __name__ == "__main__":
    check(sys.stdin)
    print("OpenRec Kafka topics are replicated")
