"""Measure clock drift and cohort quality without consuming future events."""

from bisect import bisect_right
from collections import Counter

DAY = 86400
BINS = (DAY, 3 * DAY, 7 * DAY, 14 * DAY, 30 * DAY)


def distribution(ids, history, clock, index):
    # Bucket zero means no observations. A real event at the clock belongs in bucket one.
    counts = [0] * (len(BINS) + 2)
    for key in ids:
        bucket = 1 + bisect_right(BINS, clock - history[key][index]) if key in history else 0
        counts[bucket] += 1
    return counts


def drift(ids, before, after, start, end):
    result = {"entities": len(ids), "new_history": len(after.keys() - before.keys())}
    for index, name in enumerate(("age_seconds", "recency_seconds")):
        a = distribution(ids, before, start, index)
        b = distribution(ids, after, end, index)
        result[name] = {
            "training": a,
            "serving": b,
            "total_variation": sum(abs(x - y) for x, y in zip(a, b)) / (2 * len(ids)),
        }
    return result


class HistoryMonitor:
    """Compare all catalog entities at two snapshots, then segment final lists."""

    def __init__(self, users, items, start, end):
        if not 0 < start < end or not users or not items:
            raise ValueError("history drift needs populated snapshots at increasing cutoffs")
        self.start = start
        self.end = end
        self.entities = {"user": users, "item": items}
        self.before = {"user": {}, "item": {}}
        self.after = {"user": {}, "item": {}}
        self.cohorts = {
            name: Counter(cards=0, hits=0, positives=0)
            for name in ("established", "new_history", "no_history")
        }

    def observe(self, event):
        stamp = int(event["time"])
        if stamp >= self.end:
            raise ValueError("history event past replay cutoff")
        for role in self.entities:
            key = event[role + "_id"]
            if key not in self.entities[role]:
                raise ValueError("unknown history entity")
            for snapshot in (self.before, self.after) if stamp < self.start else (self.after,):
                times = snapshot[role].setdefault(key, [stamp, stamp])
                times[0] = min(times[0], stamp)
                times[1] = max(times[1], stamp)

    def group(self, item):
        if item in self.before["item"]:
            return self.cohorts["established"]
        if item in self.after["item"]:
            return self.cohorts["new_history"]
        return self.cohorts["no_history"]

    def record(self, relevant, ids):
        for item in relevant:
            self.group(item)["positives"] += 1
        for item in ids:
            group = self.group(item)
            group["cards"] += 1
            group["hits"] += int(item in relevant)

    def report(self):
        return {
            "feature_cutoff_time": self.start,
            "replay_cutoff_time": self.end,
            "bucket_lower_seconds": [None, 0, *BINS],
            "drift": {
                role: drift(ids, self.before[role], self.after[role], self.start, self.end)
                for role, ids in self.entities.items()
            },
            "item_cohorts": {
                name: {
                    **stats,
                    "micro_recall": stats["hits"] / stats["positives"] if stats["positives"] else None,
                }
                for name, stats in self.cohorts.items()
            },
        }
