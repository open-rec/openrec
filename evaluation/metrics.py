"""Binary relevance at a fixed list depth. All queries contribute equally."""

import math
from collections import Counter


def at_k(ids, relevant, categories, k):
    if k < 1 or not relevant:
        raise ValueError("positive K and a nonempty relevant set required")
    ids = ids[:k]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate items")
    hits = [rank for rank, item in enumerate(ids, 1) if item in relevant]
    dcg = sum(1 / math.log2(rank + 1) for rank in hits)
    ideal = sum(1 / math.log2(rank + 1) for rank in range(1, min(k, len(relevant)) + 1))
    frequency = Counter(categories[item] for item in ids)
    pairs = len(ids) * (len(ids) - 1)
    same = sum(n * (n - 1) for n in frequency.values())
    return {
        "precision": len(hits) / k,
        "recall": len(hits) / len(relevant),
        "hit_rate": float(bool(hits)),
        "mrr": 1 / hits[0] if hits else 0.0,
        "ndcg": dcg / ideal,
        "diversity": 1 - same / pairs if pairs else 0.0,
    }


class Summary:
    def __init__(self, categories, k):
        self.categories = categories
        self.k = k
        self.totals = Counter()
        self.outcomes = Counter()
        self.recommended = set()
        self.hits = 0
        self.positives = 0
        self.full_lists = 0

    def record(self, outcome, ids, relevant):
        if outcome != "ok":
            ids = []
        self.outcomes[outcome] += 1
        self.recommended.update(ids)
        self.hits += len(relevant.intersection(ids))
        self.positives += len(relevant)
        self.full_lists += len(ids) == self.k
        self.totals.update(at_k(ids, relevant, self.categories, self.k))

    def report(self):
        n = sum(self.outcomes.values())
        if not n or not self.categories:
            raise ValueError("no cases or eligible items")
        metrics = {key: value / n for key, value in self.totals.items()}
        metrics["coverage"] = len(self.recommended) / len(self.categories)
        return {
            "cases": n,
            "outcomes": dict(self.outcomes),
            "full_lists": self.full_lists,
            "hits": self.hits,
            "positives": self.positives,
            "unique_recommended": len(self.recommended),
            "catalog_size": len(self.categories),
            "metrics": metrics,
        }
