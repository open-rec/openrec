import importlib.util
from pathlib import Path
import socket
import unittest
from unittest.mock import patch

source = Path(__file__).resolve().parents[1] / "runtime/doctor.py"
spec = importlib.util.spec_from_file_location("doctor", source)
doctor = importlib.util.module_from_spec(spec)
spec.loader.exec_module(doctor)


class DoctorTest(unittest.TestCase):
    def test_collect_all_services_and_reject_duplicate_bindings(self):
        service = {"image": "example", "ports": [{"protocol": "tcp", "published": "9200"}]}
        configs = [{"name": "infra", "services": {"es": service}}]
        ports, images, _ = doctor.collect(configs)
        self.assertEqual(ports, {9200: "es", 12345: "Web Demo"})
        self.assertEqual(images, {"example"})
        configs[0]["services"]["other"] = service
        with self.assertRaisesRegex(ValueError, "9200"):
            doctor.collect(configs)

    def test_aggregate_conflicts_but_allow_shared_platform(self):
        containers = ("redis|infra|redis|running|127.0.0.1:6380->6379/tcp\n"
                      "app|other|proxy|running|0.0.0.0:13579->80/tcp\n"
                      "es|unrelated|other|exited|")
        with patch.object(doctor, "output", return_value=containers), patch.object(doctor, "occupied", return_value=True):
            errors = doctor.check_ports([{"name": "infra"}], "cluster",
                                        {6380: "redis", 13579: "rec-server", 9200: "es"}, {"es": "infra"})
        self.assertEqual(len(errors), 3)
        self.assertIn("container name es", errors[0])
        self.assertIn("9200", errors[1])
        self.assertIn("13579", errors[2])

    def test_bundle_pulls_only_external_images_even_for_one_shot_services(self):
        local = "localhost/open-rec/openrec/rec-algorithm:v1"
        configs = [{"services": {"db": {"image": "postgres:15"},
                                 "init": {"image": local}}},
                   {"services": {"training": {"image": local, "build": {"context": "."}}}}]
        _, images, _ = doctor.collect(configs)
        builds, pulls = doctor.workspace_images(configs, images, "jdk:21")
        self.assertEqual(builds, {local})
        self.assertEqual(pulls, {"postgres:15", "jdk:21"})
        with self.assertRaisesRegex(ValueError, "missing its build definition"):
            doctor.workspace_images(configs[:1], images, "jdk:21")

    def test_native_listener(self):
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen()
            self.assertTrue(doctor.occupied(listener.getsockname()[1]))
