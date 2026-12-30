"""Rank training may retry an explicit busy rejection, never ambiguous outcomes."""
import io
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

DAGS = Path(__file__).resolve().parents[2] / "deploy/cluster/airflow/dags"
with patch.object(sys, "path", [str(DAGS), *sys.path]):
    from openrec_workflows.training import submit_training


def rejection(status=409, body=b'{"reason":"runner_busy"}'):
    return HTTPError("http://runner", status, "rejected", {}, io.BytesIO(body))


class TrainingAdmissionTest(unittest.TestCase):
    @patch("openrec_workflows.training.time.sleep")
    @patch("openrec_workflows.training.urllib.request.urlopen")
    def test_retries_busy_with_same_revision(self, send, sleep):
        send.side_effect = [rejection(), io.BytesIO(b'{"status":"success"}')]
        body = {"revision": "r001", "model_type": "fm"}
        self.assertEqual(submit_training(body), {"status": "success"})
        self.assertEqual([json.loads(c.args[0].data) for c in send.call_args_list], [body, body])
        sleep.assert_called_once_with(5)

    @patch("openrec_workflows.training.time.sleep")
    @patch("openrec_workflows.training.urllib.request.urlopen")
    def test_busy_wait_is_bounded(self, send, sleep):
        send.side_effect = [rejection(), rejection()]
        with self.assertRaisesRegex(RuntimeError, "runner_busy"):
            submit_training({}, attempts=2)
        self.assertEqual(send.call_count, 2)
        sleep.assert_called_once_with(5)

    def test_never_replay_ambiguous_or_permanent_errors(self):
        for exc in (rejection(400), rejection(500), rejection(409, b"{}"),
                    rejection(409, b"invalid"), TimeoutError("lost response")):
            with self.subTest(exc=exc), patch("urllib.request.urlopen", side_effect=exc) as send:
                with self.assertRaises((RuntimeError, TimeoutError)):
                    submit_training({})
                send.assert_called_once()
