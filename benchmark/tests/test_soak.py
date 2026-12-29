import json
import unittest

from benchmark.cluster.soak import classify, passed, summary


class SoakTest(unittest.TestCase):
    def row(self, size=10, **changes):
        flags = dict(timedOut=False, degraded=False)
        flags.update(changes)
        items = [dict(id=str(i), score=0.1, rankScore=0.5) for i in range(size)]
        data = dict(status=True, code=200, data=dict(context=flags, results=items))
        status, items, flags = classify(200, json.dumps(data))
        return "item", status, 12.3, len(items), flags

    def test_rejects_partial_timed_out_or_unverifiable_lists(self):
        good = self.row()
        for bad in (self.row(9), self.row(timedOut=True), self.row(degraded=True),
                    self.row(degraded=None)):
            self.assertFalse(passed({"item": summary([good, bad])}, None))
        self.assertEqual(classify(503, b"")[0], "http_503")

    def test_empty_or_failed_writes_fail_only_when_requested(self):
        stats = {"item": summary([self.row()])}
        self.assertTrue(passed(stats, None))
        self.assertTrue(passed(stats, {"ok": 1}))
        self.assertFalse(passed(stats, {}))
        self.assertFalse(passed(stats, {"ok": 1, "failed": 1}))
        with self.assertRaises(ValueError):
            summary([])
