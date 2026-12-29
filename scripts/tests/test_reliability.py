"""Keep application replication, local storage and platform service boundaries explicit."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[2]
WORKSPACE = ROOT.parent


class ReliabilityTest(unittest.TestCase):
    def test_init_jar_matches_distribution(self):
        version = (ROOT / "VERSION").read_text().strip()
        self.assertIn(f"rec-example-init-{version}-jar-with-dependencies.jar",
                      (ROOT / "init/tools/init.sh").read_text())
        self.assertIn(f"rec-spark-{version}.jar", (ROOT / "cluster/start.sh").read_text())
        self.assertIn(f"rec-example-web-{version}.jar", (ROOT / "scripts/lib/startup.sh").read_text())

    @unittest.skipUnless(shutil.which("docker") and (WORKSPACE / "bigdata-platform").is_dir(),
                         "requires the distribution checkout and Compose")
    def test_platform_database_is_independent(self):
        env = {**os.environ, "OPENREC_PLATFORM_DIR": str(ROOT / "platform"),
               "AIRFLOW_DAGS_PATH": str(ROOT / "cluster/airflow/dags"), "OPENREC_METADATA_USER": "test_role"}
        base = WORKSPACE / "bigdata-platform/docker-compose.yml"
        def resolve(profile, overlay):
            return json.loads(subprocess.check_output([
                "docker", "compose", "-f", str(base), "-f", str(ROOT / f"platform/{overlay}.yml"),
                "--profile", profile, "config", "--format", "json"], env=env))["services"]
        self.assertNotIn("postgresql", resolve("redis", "standalone"))
        ha = resolve("airflow", "ha")
        for service in ("airflow-scheduler", "airflow-dag-processor"):
            self.assertEqual(ha[service]["environment"]["OPENREC_APP_GATEWAY"], "openrec-gateway")
        pg = resolve("postgresql", "cluster")["postgresql"]
        self.assertFalse(pg.get("ports"))
        self.assertEqual("openrec", pg["environment"]["POSTGRES_DB"])
        self.assertEqual("test_role", pg["environment"]["APP_DB_USER"])
        self.assertNotEqual("test_role", pg["environment"]["POSTGRES_USER"])
        self.assertIn("app-pgdata", [mount["source"] for mount in pg["volumes"]])

    @unittest.skipUnless(shutil.which("docker") and (WORKSPACE / "rec-server").is_dir(),
                         "requires the distribution checkout and Compose")
    def test_two_replicas_keep_local_outboxes_and_share_publications(self):
        spec = importlib.util.spec_from_file_location("ha", ROOT / "cluster/ha/compose.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        def config(mode):
            return json.loads(subprocess.check_output([
                "docker", "compose", "-f", str(ROOT / mode / "docker-compose.yml"), "config", "--format", "json"]))
        small = config("standalone")["services"]
        self.assertTrue(small["rec-server"]["environment"]["OPENREC_RUNTIME_JDBC"].startswith("jdbc:sqlite:"))
        self.assertEqual("sqlite", small["rec-console"]["environment"]["OPENREC_METADATA_URL"])
        env = dict(os.environ, OPENREC_METADATA_PASSWORD="qa$literal!secret")
        resolved = json.loads(subprocess.check_output(
            ["python3", str(ROOT / "cluster/ha/compose.py"), "config", "--format", "json"], env=env))
        original = json.loads(subprocess.check_output(
            ["docker", "compose", "-f", str(ROOT / "cluster/docker-compose.yml"),
             "config", "--format", "json"], env=env))
        self.assertEqual(original["services"]["rec-server"]["environment"]["OPENREC_METADATA_PASSWORD"],
                         resolved["services"]["rec-console-peer"]["environment"]["PGPASSWORD"])
        standard = config("cluster")
        runner = "rec-algorithm-runner"
        self.assertEqual(standard["services"][runner]["environment"]["REC_CONSOLE_URL"],
                         "http://rec-console:8095")
        services = module.replicate(standard)["services"]
        self.assertEqual(services[runner]["environment"]["REC_CONSOLE_URL"],
                         "http://openrec-gateway:8095")
        def volume(name, path):
            return next(m["source"] for m in services[name]["volumes"] if m["target"] == path)
        self.assertNotEqual(volume("rec-server", "/var/lib/rec-server"),
                            volume("rec-server-peer", "/var/lib/rec-server"))
        self.assertEqual(volume("rank-engine", "/models"), volume("rank-engine-peer", "/models"))
        self.assertEqual(len(services["openrec-gateway"]["ports"]), 3)
        for suffix in ("", "-peer"):
            for name in ("rank-engine", "rec-console", "rec-server"):
                self.assertFalse(services[name + suffix].get("ports"))
            self.assertEqual(services["rec-server" + suffix]["environment"]["RANK_HOST"], "openrec-gateway")
