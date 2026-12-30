"""Exercise the real platform wrapper without starting or stopping containers."""
import json
import os
from pathlib import Path
import runpy
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[2]
PLATFORM = ROOT.parent / "bigdata-platform"
CHECK_TOPICS = runpy.run_path(str(ROOT / "deploy/platform/check_topics.py"))["check"]


def configuration(mode=None, **overrides):
    env = dict(os.environ)
    for key in ("KAFKA_TOPICS", "COMPOSE_FILE", "OPENREC_MODEL_ROOT", "AIRFLOW_DAGS_PATH",
                "ES_CLUSTER_NAME", "OPENREC_HA", "GF_LIVE_MAX_CONNECTIONS",
                "OPENREC_STANDALONE_CPUSET", "OPENREC_CLUSTER_REC_CPUSET", "OPENREC_CLUSTER_RANK_CPUSET",
                "OPENREC_CLUSTER_ES_CPUSET", "OPENREC_CLUSTER_REDIS_CPUSET"):
        env.pop(key, None)
    env.update(SERVING_GRAPH_TOKEN="test-injection", **overrides)
    cmd = ([ROOT / "deploy/platform/platform.sh", mode] if mode else [PLATFORM / "platform.sh"])
    result = subprocess.run([*cmd, "config", "--format", "json"], env=env,
                            cwd=ROOT / "init", check=True, text=True, stdout=subprocess.PIPE)
    return json.loads(result.stdout)["services"]


def mounts(services, name):
    return {v["target"]: v["source"] for v in services[name]["volumes"]}


class PlatformOverridesTest(unittest.TestCase):
    def test_cluster_name_does_not_change_the_elasticsearch_endpoint(self):
        for mode, overrides, expected in (
            (None, {}, "elasticsearch"),
            (None, {"ES_CLUSTER_NAME": "shared-search"}, "shared-search"),
            ("standalone", {}, "openrec-es"),
            ("cluster", {}, "openrec-es"),
            ("standalone", {"ES_CLUSTER_NAME": "local-search"}, "local-search"),
            ("cluster", {"ES_CLUSTER_NAME": "qa-search", "OPENREC_HA": "true"}, "qa-search"),
        ):
            with self.subTest(mode=mode, overrides=overrides):
                services = configuration(mode, **overrides)
                node = services["elasticsearch"]
                self.assertEqual(node["environment"]["ES_CLUSTER_NAME"], expected)
                self.assertEqual(node["hostname"], "elasticsearch")
                self.assertIn("/usr/share/elasticsearch/config/elasticsearch.yml",
                              mounts(services, "elasticsearch"))
                self.assertTrue(any(arg.endswith("@elasticsearch:9200")
                                    for arg in services["elasticsearch-exporter"]["command"]))

    def test_postgres_image_tag_is_shared_by_independent_stores(self):
        services = configuration("cluster", POSTGRES_VERSION="test-tag")
        stores = [services[name] for name in ("postgresql", "hive-metastore-db", "airflow-db")]
        self.assertEqual({store["image"] for store in stores}, {"postgres:test-tag"})
        data = "/var/lib/postgresql/data"
        self.assertEqual({mounts(services, name)[data] for name in
                          ("postgresql", "hive-metastore-db", "airflow-db")},
                         {"app-pgdata", "hive-pgdata", "airflow-pgdata"})

    def test_spark_build_uses_upstream_or_explicit_mirror(self):
        key = "SPARK_PIP_INDEX_URL"
        for mirror in ("", "https://example.org/simple"):
            with self.subTest(mirror=mirror):
                services = configuration("cluster", **{key: mirror})
                for name in ("spark-master", "spark-worker-1", "spark-worker-2"):
                    self.assertEqual(services[name]["build"]["args"][key],
                                     mirror or "https://pypi.org/simple")

    def test_console_build_uses_upstream_or_explicit_mirror(self):
        key = "CONSOLE_PIP_INDEX_URL"
        for mode in ("standalone", "cluster"):
            for mirror in ("", "https://example.org/simple"):
                with self.subTest(mode=mode, mirror=mirror):
                    apps = json.loads(subprocess.check_output(
                        ["docker", "compose", "-f", ROOT / "deploy" / mode / "docker-compose.yml",
                         "config", "--format", "json"], env={**os.environ, key: mirror},
                    ))["services"]
                    self.assertEqual(apps["rec-console"]["build"]["args"][key],
                                     mirror or "https://pypi.org/simple")

    def test_cpu_affinity_applies_only_to_the_two_standalone_jvms(self):
        key = "OPENREC_STANDALONE_CPUSET"
        for mode, cpus in (("standalone", "1,3,8-12"), ("standalone", ""), ("cluster", "2-9")):
            with self.subTest(mode=mode, cpus=cpus):
                platform = configuration(mode, **{key: cpus})
                apps = json.loads(subprocess.check_output(
                    ["docker", "compose", "-f", ROOT / "deploy" / mode / "docker-compose.yml",
                     "config", "--format", "json"], env={**os.environ, key: cpus},
                ))["services"]
                expected = cpus if mode == "standalone" else ""
                self.assertEqual(platform["elasticsearch"].get("cpuset", ""), expected)
                self.assertEqual(apps["rec-server"].get("cpuset", ""), expected)
                self.assertFalse(platform["redis"].get("cpuset"))
                self.assertFalse(apps["rec-console"].get("cpuset"))

    def test_cluster_placement_does_not_restrict_offline_or_standalone_services(self):
        cpus = dict(OPENREC_CLUSTER_REC_CPUSET="0-7", OPENREC_CLUSTER_RANK_CPUSET="8-11",
                    OPENREC_CLUSTER_ES_CPUSET="12-21", OPENREC_CLUSTER_REDIS_CPUSET="22-23")
        for mode in ("cluster", "standalone"):
            for enabled in (False, True):
                settings = cpus if enabled else dict.fromkeys(cpus, "")
                env = dict(os.environ, OPENREC_STANDALONE_CPUSET="", **settings)
                apps = json.loads(subprocess.check_output(
                    ["docker", "compose", "-f", ROOT / "deploy" / mode / "docker-compose.yml",
                     "config", "--format", "json"], env=env,
                ))["services"]
                services = {**configuration(mode, **settings), **apps}
                assigned = {name: service["cpuset"] for name, service in services.items()
                            if service.get("cpuset")}
                expected = {"rec-server": "0-7", "rank-engine": "8-11", "elasticsearch": "12-21",
                            "redis": "22-23"} if enabled and mode == "cluster" else {}
                self.assertEqual(assigned, expected)

    def test_generic_platform_is_usable_without_an_application(self):
        base = configuration()
        self.assertFalse(base["kafka-init"]["environment"]["KAFKA_TOPICS"])
        self.assertNotIn("/etc/grafana/provisioning/dashboards", mounts(base, "grafana"))
        self.assertNotIn("GF_AUTH_ANONYMOUS_ENABLED", base["grafana"]["environment"])
        self.assertNotIn("GF_LIVE_MAX_CONNECTIONS", base["grafana"]["environment"])
        self.assertNotIn("SERVING_GRAPH_TOKEN", base["airflow-scheduler"]["environment"])
        self.assertNotIn("/opt/openrec/dag-config", mounts(base, "airflow-scheduler"))
        path = mounts(base, "prometheus")["/etc/prometheus/prometheus.yml"]
        self.assertNotRegex(Path(path).read_text(), "rec-server|rank-engine")
        self.assertEqual(configuration(KAFKA_TOPICS="one,two")["kafka-init"]["environment"]
                         ["KAFKA_TOPICS"], "one,two")

    def test_console_dashboard_defaults_to_http_polling(self):
        for mode in ("standalone", "cluster"):
            with self.subTest(mode=mode):
                self.assertEqual(configuration(mode)["grafana"]["environment"]["GF_LIVE_MAX_CONNECTIONS"], "0")
                custom = configuration(mode, GF_LIVE_MAX_CONNECTIONS="25")
                self.assertEqual(custom["grafana"]["environment"]["GF_LIVE_MAX_CONNECTIONS"], "25")

    def test_cluster_scrapes_only_run_with_their_exporters(self):
        for mode in ("standalone", "cluster"):
            with self.subTest(mode=mode):
                # Switching modes overrides a stale setting in the caller's environment.
                opposite = "cluster" if mode == "standalone" else "standalone"
                services = configuration(mode, PLATFORM_MONITORING_MODE=opposite)
                files = mounts(services, "prometheus")
                jobs = "\n".join(Path(path).read_text() for target, path in files.items()
                                 if target.startswith("/etc/prometheus/") and target.endswith(".yml"))
                for name in ("prometheus", "elasticsearch", "redis", "rec-server"):
                    self.assertEqual(jobs.count("job_name: " + name + "\n"), 1)
                for name in ("kafka", "hbase", "rank-engine"):
                    self.assertEqual(jobs.count("job_name: " + name + "\n"), int(mode == "cluster"))

    def test_application_targets_and_dag_contracts(self):
        for mode in ("standalone", "cluster"):
            with self.subTest(mode=mode):
                services = configuration(mode)
                grafana = mounts(services, "grafana")
                dashboard = Path(grafana["/etc/grafana/provisioning/dashboards"]) / "json/rec-server-api.json"
                self.assertEqual(json.loads(dashboard.read_text())["uid"], "openrec-rec-server-api")
                jobs = {Path(path).stem for target, path in mounts(services, "prometheus").items()
                        if target.startswith("/etc/prometheus/scrape.d/")
                        and target != "/etc/prometheus/scrape.d/infrastructure.yml"}
                self.assertEqual(jobs, {"rec-server", "rank-engine"} if mode == "cluster" else {"rec-server"})
                topics = services["kafka-init"]["environment"]["KAFKA_TOPICS"]
                self.assertEqual(topics, "item,user,event,experiment" if mode == "cluster" else "")
                for name in ("airflow-api-server", "airflow-init", "airflow-dag-processor", "airflow-scheduler"):
                    env = services[name]["environment"]
                    expected = "test-injection" if mode == "cluster" and name == "airflow-scheduler" else None
                    self.assertEqual(env.get("SERVING_GRAPH_TOKEN"), expected)
                if mode == "cluster":
                    for name in ("airflow-scheduler", "airflow-dag-processor"):
                        volumes = mounts(services, name)
                        self.assertEqual(Path(volumes["/opt/airflow/dags"]).resolve(),
                                         ROOT / "deploy/cluster/airflow/dags")
                        self.assertEqual(volumes["/opt/openrec/dag-config"], "dag-config")

    def test_replication_check_covers_all_ingestion_topics(self):
        lines = [f"Topic: {topic} PartitionCount: 12 ReplicationFactor: 3"
                 for topic in ("user", "item", "event", "experiment")]
        CHECK_TOPICS(lines)
        for bad in (lines[1:], [lines[0][:-1] + "30", *lines[1:]]):
            with self.assertRaisesRegex(SystemExit, "user"):
                CHECK_TOPICS(bad)
