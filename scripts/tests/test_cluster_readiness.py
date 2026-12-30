"""Exercise HiveServer2 startup without a Docker daemon or real delays."""
from pathlib import Path
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[2]


class ClusterReadinessTest(unittest.TestCase):
    def probe(self, *states):
        return subprocess.run(
            ["bash", "-euc", """
            WORKSPACE="$(dirname "$PWD")"
            source deploy/cluster/init.sh
            die() { echo "$*" >&2; return 1; }
            docker() {
                [[ "$1" == inspect && "${!#}" == hiveserver2 ]] || return 1
                local state
                read -r state || return 1
                echo "$state"
            }
            sleep() { echo "wait"; }
            wait_for_hiveserver2
            """], cwd=ROOT, input="".join(state + "\n" for state in states),
            text=True, capture_output=True, timeout=10)

    def test_waits_only_while_starting(self):
        result = self.probe("running starting", "running starting", "running healthy")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), ["wait", "wait"])

    def test_stopped_or_unhealthy_container_fails_immediately(self):
        for state in ("exited healthy", "running unhealthy"):
            with self.subTest(state=state):
                result = self.probe(state, "running healthy")
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(state, result.stderr)
                self.assertEqual(result.stdout, "")

    def test_startup_has_a_deadline(self):
        result = self.probe(*(["running starting"] * 200))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("timed out", result.stderr)
