"""Exercise topology selection with synthetic sysfs entries and no live Docker daemon."""

import os
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch


MODULE = Path(__file__).resolve().parents[1] / "runtime" / "service-cpus.py"
cpus = runpy.run_path(str(MODULE))


class ServiceCpusTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.system = Path(tmp.name)

    def node(self, node, physical):
        entries = []
        for core in physical:
            siblings = f"{core},{core + 100}"
            entries.append(siblings)
            for thread in (core, core + 100):
                path = self.system / f"cpu/cpu{thread}/topology"
                path.mkdir(parents=True)
                (path / "thread_siblings_list").write_text(siblings)
        path = self.system / f"node/node{node}"
        path.mkdir(parents=True)
        (path / "cpulist").write_text(",".join(entries))

    def test_large_host_uses_only_one_thread_per_core_on_one_node(self):
        self.node(0, range(48))
        self.node(1, range(48, 96))
        (self.system / "node/node0/cpulist").write_text("0-47,100-147\n")
        self.assertEqual(cpus["choose_cpus"](self.system, set(range(196))), "0-23")
        # Restrict the first node and leave only the sibling threads on the second.
        allowed = set(range(24)) | set(range(148, 196))
        self.assertEqual(cpus["choose_cpus"](self.system, allowed), "148-171")

    def test_non_contiguous_cpu_numbers_are_preserved(self):
        self.node(0, range(0, 48, 2))
        self.node(1, range(1, 48, 2))
        selected = cpus["choose_cpus"](self.system, set(range(48)))
        self.assertEqual(list(cpus["cpu_ids"](selected)), list(range(0, 48, 2)))

    def test_cluster_placement_preserves_whole_physical_cores(self):
        self.node(0, range(0, 48, 2))
        self.node(1, range(1, 48, 2))
        selected = cpus["choose_cpus"](self.system, set(range(48)))
        self.assertEqual(cpus["cluster_sets"]("shared", selected), (selected,) * 4)
        groups = [list(cpus["cpu_ids"](spec)) for spec in cpus["cluster_sets"]("split", selected)]
        self.assertEqual(list(map(len, groups)), [8, 4, 10, 2])
        self.assertEqual(sum(groups, []), list(range(0, 48, 2)))
        self.assertEqual(cpus["cluster_sets"]("split", "0-23"), ("0-7", "8-11", "12-21", "22-23"))
        for mode in ("shared", "split"):
            self.assertEqual(cpus["cluster_sets"](mode, ""), ())

    def test_small_single_node_or_restricted_host_keeps_default(self):
        self.node(0, range(48))
        self.assertEqual(cpus["choose_cpus"](self.system, set(range(200))), "")
        self.node(1, range(48, 56))
        allowed = set(range(16)) | set(range(100, 116)) | set(range(48, 56))
        self.assertEqual(cpus["choose_cpus"](self.system, allowed), "")

    @patch.dict(os.environ, {}, clear=True)
    @patch("sys.platform", "linux")
    @patch("os.sched_getaffinity", return_value=set(range(96)), create=True)
    @patch("subprocess.check_output")
    def test_auto_selection_requires_local_engine_with_cpuset_support(self, docker, _affinity):
        self.node(0, range(48))
        self.node(1, range(48, 96))
        host = os.uname()
        info = f"{host.nodename} {host.release} {os.cpu_count()}"
        docker.return_value = f"{info} false"
        self.assertEqual(cpus["local_cpus"](self.system), "")
        docker.return_value = f"{info} true"
        self.assertEqual(cpus["local_cpus"](self.system), "0-23")
        (self.system / "cpu/cpu0/topology/thread_siblings_list").unlink()
        self.assertEqual(cpus["local_cpus"](self.system), "")

    @patch.dict(os.environ, {}, clear=True)
    @patch("sys.platform", "linux")
    @patch("os.sched_getaffinity", return_value=set(range(96)), create=True)
    @patch("subprocess.check_output")
    def test_unavailable_or_remote_engine_keeps_default(self, docker, _affinity):
        docker.return_value = "another-host kernel 96"
        self.assertEqual(cpus["local_cpus"](), "")
        docker.side_effect = subprocess.TimeoutExpired("docker", 5)
        self.assertEqual(cpus["local_cpus"](), "")
        docker.reset_mock()
        for key in ("DOCKER_HOST", "DOCKER_CONTEXT"):
            with patch.dict(os.environ, {key: "remote"}):
                self.assertEqual(cpus["local_cpus"](), "")
        docker.assert_not_called()
