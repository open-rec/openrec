import unittest

from benchmark.reporting.telemetry import cost_table, costs, snapshot


def scrape(cpu, gc, count, seconds, start=123):
    return snapshot(f"""
process_start_time_seconds{{application="rec-server"}} {start}
process_cpu_time_ns_total{{application="rec-server"}} {cpu}
jvm_memory_used_bytes{{area="heap",id="A"}} 1048576
jvm_memory_used_bytes{{area="heap",id="B"}} 2097152
jvm_memory_used_bytes{{area="nonheap",id="C"}} 1048576
jvm_gc_pause_seconds_sum{{cause="A"}} {gc}
jvm_gc_pause_seconds_count{{cause="A"}} {count}
openrec_graph_node_latency_seconds_sum{{target="item",node="rank",status="SUCCESS"}} {seconds}
openrec_graph_node_latency_seconds_count{{target="item",node="rank",status="SUCCESS"}} {count}
openrec_graph_node_latency_seconds_count{{target="user",node="rank",status="SUCCESS"}} 55
openrec_graph_node_latency_seconds_sum{{target="user",node="rank",status="SUCCESS"}} 77
openrec_graph_node_queue_latency_seconds_count{{target="item",node="rank"}} {count}
openrec_graph_node_queue_latency_seconds_sum{{target="item",node="rank"}} {seconds / 2}
""")


class TelemetryTest(unittest.TestCase):
    def test_delta_units_and_report(self):
        result = costs(scrape(2e9, 0.025, 10, 5), scrape(5e9, 0.125, 110, 6))
        self.assertEqual(result["gc_pauses"], 100)
        self.assertEqual(result["gc_pause_ms"], 100)
        self.assertEqual(result["cpu_seconds"], 3)
        self.assertEqual(result["heap_after_mib"], 3)
        self.assertEqual(result["nodes"]["rank"]["execution_mean_ms"], 10)
        self.assertEqual(result["nodes"]["rank"]["queue_mean_ms"], 5)
        table = cost_table([{"concurrency": 1, "rec_server": result}])
        self.assertIn("rank · 10.000", table[-1])

    def test_missing_reset_and_restart(self):
        before = scrape(2e9, 0.025, 10, 5)
        self.assertIsNone(costs(before, None))
        self.assertIsNone(costs(before, scrape(3e9, 0.125, 110, 6, start=124)))
        reset = costs(before, scrape(1e9, 0.001, 1, 1))
        self.assertIsNone(reset["cpu_seconds"])
        self.assertIsNone(reset["gc_pause_ms"])
        self.assertEqual(reset["nodes"], {})
        self.assertEqual(cost_table([{"concurrency": 1}]), [])
