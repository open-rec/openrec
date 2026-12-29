"""Exercise two real JVMs, the application PostgreSQL service and HAProxy in a disposable network."""
import json
import os
from pathlib import Path
import secrets
import signal
import subprocess
import sys
import time
from urllib import error, request

if __package__:
    from . import ha_checks
else:
    import ha_checks


FULL = os.environ.get("OPENREC_RELIABILITY_DATA") == "1"


def add_serving(workspace, services, volumes, jars, version, password):
    root = workspace / "openrec"
    model = root / "model"
    init = Path(os.environ.get("OPENREC_TEST_INIT_DIR", jars.parent / "openrec/init/target")) / f"rec-example-init-{version}-jar-with-dependencies.jar"
    if not init.is_file() or not (model / "default.manifest.json").is_file():
        raise RuntimeError("Build the init JAR and prepare default fixture model artifacts first")
    services["seed"] = {
        "image": services["rec-server"]["image"],
        "volumes": [f"{init}:/init.jar:ro", f"{model}:/models:ro", f"{root}/data/test:/data:ro"],
        "entrypoint": ["java", "-XX:ActiveProcessorCount=4", "-Xmx2g", "-cp", "/init.jar",
                       "com.openrec.example.InitServingData", "cluster", "redis", "6379",
                       "elasticsearch", "9200", "elastic", password, "/data", "/models"],
        "depends_on": {"elasticsearch": {"condition": "service_healthy"},
                       "redis": {"condition": "service_started"}}}
    # A single isolated KRaft broker is enough to exercise producer acknowledgement and replay.
    services["kafka"] = {
        "image": os.environ.get("OPENREC_TEST_KAFKA_IMAGE", "openrec/kafka:3.7.1"),
        "environment": {"KAFKA_HEAP_OPTS": "-Xms256m -Xmx512m -XX:ActiveProcessorCount=2"},
        "entrypoint": ["bash", "-ec", """
            cp "$$KAFKA_HOME/config/kraft/server.properties" /tmp/broker.properties
            sed -i 's|^advertised.listeners=.*|advertised.listeners=PLAINTEXT://kafka:9092|' /tmp/broker.properties
            if [[ ! -f /tmp/kraft-combined-logs/meta.properties ]]; then
                kafka-storage.sh format -t "$$(kafka-storage.sh random-uuid)" -c /tmp/broker.properties
            fi
            exec kafka-server-start.sh /tmp/broker.properties
        """]}
    volumes["rank-state"] = {}
    services["gateway"]["ports"].append("127.0.0.1::8095")
    for suffix in ("", "-peer"):
        services["rec-console" + suffix] = {
            "image": os.environ.get("OPENREC_TEST_CONSOLE_IMAGE", "openrec/rec-console:latest"),
            "environment": {"PGUSER": "openrec", "PGPASSWORD": password, "OPENREC_MODE": "cluster",
                            "ES_PASSWORD": password, "ES_VERIFY_CERTS": "false",
                            "OPENREC_METADATA_URL": "postgresql://postgresql:5432/openrec",
                            "REC_SERVER_URL": "http://gateway:13579", "RANK_ENGINE_URL": "http://gateway:8123",
                            "SERVING_GRAPH_TOKEN": services["rec-server"]["environment"]["SERVING_GRAPH_TOKEN"],
                            "OPENREC_FACT_REPLICAS": "http://rec-server:13579,http://rec-server-peer:13579",
                            "PYTHONDONTWRITEBYTECODE": "1"},
            "volumes": [f"{workspace}/rec-console/rec_console:/opt/rec-console/rec_console:ro"],
            "ports": ["127.0.0.1::8095"]}
        ranking = services["rank-engine" + suffix] = {
            "image": os.environ.get("OPENREC_TEST_RANK_IMAGE", "openrec/rank-engine:latest"),
            "ports": ["127.0.0.1::8123"], "entrypoint": ["bash", "start.sh"], "working_dir": "/opt/openrec/rank-engine",
            "volumes": ["rank-state:/models", f"{model}:/bootstrap-models:ro",
                        f"{workspace}/rank-engine:/opt/openrec/rank-engine:ro",
                        f"{workspace}/rec-algorithm:/algorithm:ro"],
            "environment": {"REDIS_HOST": "redis", "MODEL_REQUIRED": "true", "MODEL_DEVICE": "cpu",
                            "MODEL_STATE_DIR": "/models/active", "MODEL_SYNC_SECONDS": "2",
                            "OMP_NUM_THREADS": "2", "OPENBLAS_NUM_THREADS": "1", "MODEL_TYPE": "lr",
                            "PYTHONPATH": "/algorithm", "PYTHONDONTWRITEBYTECODE": "1"},
            "depends_on": {"seed": {"condition": "service_completed_successfully"}},
            "healthcheck": {"test": ["CMD", "python", "-c",
                                     "import urllib.request; urllib.request.urlopen('http://localhost:8123/health')"],
                            "interval": "2s", "retries": 60}}
        for target, prefix in (("item", ""), ("user", "USER_")):
            base = f"/bootstrap-models/rank/{target}/lr/lr"
            ranking["environment"][prefix + "MODEL_PATH"] = base + ".pth"
            ranking["environment"][prefix + "MODEL_FEATURE_PATH"] = base + ".features.json"
        server = services["rec-server" + suffix]
        server["depends_on"]["rank-engine" + suffix] = {"condition": "service_healthy"}
        server["environment"].update(RANK_HOST="gateway", RANK_PORT="8123",
                                     SPRING_KAFKA_BOOTSTRAP_SERVERS="kafka:9092",
                                     RECOMMEND_WARMUP_USER_ID="user_0", RECOMMEND_WARMUP_SCENE="scene_0",
                                     RECOMMEND_WARMUP_REQUESTS="64", RECOMMEND_WARMUP_CONCURRENCY="4")


def stack(workspace, token, password):
    root = workspace / "openrec"
    platform = workspace / "bigdata-platform"
    pg = json.loads(subprocess.check_output(
        ["docker", "compose", "-f", str(platform / "docker-compose.yml"),
         "-f", str(root / "platform/cluster.yml"), "--profile", "postgresql",
         "config", "--format", "json", "postgresql"],
        env={**os.environ, "OPENREC_PLATFORM_DIR": str(root / "platform"),
             "AIRFLOW_DAGS_PATH": str(root / "cluster/airflow/dags")}))["services"]["postgresql"]
    pg.pop("profiles", None)
    pg.pop("networks", None)
    pg.update(restart="no")
    pg["healthcheck"]["interval"] = "2s"
    pg["environment"].update(APP_DB_USER="openrec", APP_DB_PASSWORD=password,
                             POSTGRES_PASSWORD=secrets.token_hex(24))
    services = {"postgresql": pg, "redis": {"image": "redis:7.2-alpine"}}
    services["elasticsearch"] = {
        "image": os.environ.get("OPENREC_TEST_ES_IMAGE", "openrec/elasticsearch:8.5.0"),
        "environment": {"ELASTIC_PASSWORD": password, "ES_JAVA_OPTS": "-Xms512m -Xmx512m -XX:ActiveProcessorCount=3"},
        "ulimits": {"memlock": {"soft": -1, "hard": -1}},
        "healthcheck": {
            "test": ["CMD-SHELL", "curl -kfsS -u elastic:$$ELASTIC_PASSWORD https://localhost:9200/_cluster/health >/dev/null"],
            "interval": "3s", "retries": 30}}
    volumes = {"app-pgdata": {}}
    jars = Path(os.environ.get("OPENREC_TEST_SERVER_BUILD_DIR",
                               root / ".runtime/ci-build/rec-server"))
    version = (workspace / "rec-server/VERSION").read_text().strip()
    for name in ("rec-server", "rec-server-peer"):
        mounts = [f"{name}-data:/var/lib/rec-server"]
        volumes[name + "-data"] = {}
        for module, artifact, filename in (("server", "rec-server", "rec-server.jar"),
                                            ("contrib", "rec-contrib", "plugins/rec-contrib.jar")):
            jar = jars / module / "target" / f"{artifact}-{version}.jar"
            if not jar.is_file():
                raise RuntimeError(f"Missing {jar}. Run scripts/ci/build-components.sh first")
            mounts.append(f"{jar}:/opt/openrec/{filename}:ro")
        services[name] = {
            "image": os.environ.get("OPENREC_TEST_JAVA_IMAGE", "openrec/rec-server:latest"),
            "entrypoint": ["java", "-XX:ActiveProcessorCount=3", "-Xmx768m",
                           "-Dopenrec.operation.plugin=/opt/openrec/plugins/rec-contrib.jar",
                           "-jar", "/opt/openrec/rec-server.jar"],
            "environment": {
                "SPRING_PROFILES_ACTIVE": "cluster", "REDIS_HOSTNAME": "redis",
                "ES_HOST": "elasticsearch", "ES_PASSWORD": password, "SERVING_GRAPH_TOKEN": token,
                "OPENREC_RUNTIME_JDBC": "jdbc:postgresql://postgresql:5432/openrec",
                "OPENREC_METADATA_USER": "openrec", "OPENREC_METADATA_PASSWORD": password,
                "OPENREC_EXPERIMENT_OUTBOX": "/var/lib/rec-server/experiments.db"},
            "volumes": mounts, "ports": ["127.0.0.1::13579"],
            "depends_on": {"postgresql": {"condition": "service_healthy"},
                           "elasticsearch": {"condition": "service_healthy"}},
        }
    services["gateway"] = {
        "image": "haproxy:3.0-alpine", "ports": ["127.0.0.1::13579"],
        "volumes": [f"{root}/cluster/ha/haproxy.cfg:/usr/local/etc/haproxy/haproxy.cfg:ro"]}
    if FULL:
        add_serving(workspace, services, volumes, jars, version, password)
    return {"services": services, "volumes": volumes}


def wait_for(description, condition, seconds=60):
    start = time.monotonic()
    while time.monotonic() - start < seconds:
        try:
            if condition():
                print(f"PASS {description} ({time.monotonic()-start:.2f}s)", flush=True)
                return
        except (OSError, ValueError, subprocess.CalledProcessError):
            pass
        time.sleep(0.25)
    raise RuntimeError("Timeout waiting for " + description)


def main(workspace):
    name = "openrec-reliability-" + secrets.token_hex(6)
    token = secrets.token_hex(24)
    spec = json.dumps(stack(workspace, token, secrets.token_hex(24)))
    opener = request.build_opener(request.ProxyHandler({}))

    def compose(*args, capture=False):
        result = subprocess.run(["docker", "compose", "-p", name, "-f", "-", *args],
                                text=True, input=spec, check=True,
                                stdout=subprocess.PIPE if capture else None)
        return result.stdout.strip() if capture else None

    def endpoint(service, port="13579"):
        return "http://" + compose("port", service, port, capture=True)

    def json_api(url, data=None):
        req = request.Request(url, data=json.dumps(data).encode() if data else None,
                              headers={"Content-Type": "application/json"})
        with opener.open(req, timeout=45) as response:
            return json.load(response)

    def verify_publications(first, peer, gateway, revision):
        rank = endpoint("rank-engine", "8123")
        rank_peer = endpoint("rank-engine-peer", "8123")
        path = "/bootstrap-models/rank/item/lr/lr"
        json_api(rank + "/model/load", {"type": "lr", "model": path + ".pth",
                                        "feature": path + ".features.json"})
        model_revision = json_api(rank + "/health")["data"]["model_revisions"]["item"]
        wait_for("rank followers apply the verified release", lambda:
                 json_api(rank_peer + "/health")["data"]["model_revisions"].get("item") == model_revision)
        control = endpoint("rec-console", "8095") + "/api/serving-graph"
        via_proxy = endpoint("gateway", "8095") + "/api/serving-graph"
        current = json_api(control)
        published = json_api(control + "/publish", {"graph": current["graph"]})
        revision += 1
        wait_for("both servers synchronized after console publication",
                 lambda: synced(first, revision) and synced(peer, revision) and serving(gateway))
        consoles = [endpoint(name, "8095") for name in ("rec-console", "rec-console-peer")]
        cohort = secrets.token_hex(12)
        winner = ha_checks.start_experiment(consoles, cohort)
        revision += 1
        wait_for("live A/A plan on both replicas", lambda: synced(first, revision)
                 and synced(peer, revision) and call(peer, "plans") == call(first, "plans"))
        wait_for("console sees both replicas at the accepted generation", lambda:
                 all(json_api(url + "/api/experiments")["replicaSync"] ==
                     {"matched": 2, "total": 2, "unavailable": 0} for url in consoles))
        compose("kill", "-s", "SIGKILL", "rec-console")
        wait_for("surviving console reads shared publication history", lambda:
                 json_api(via_proxy)["history"][0]["version"] == published["version"])
        return revision, cohort, winner["ab_id"]

    def call(base, path="sync", data=None):
        req = request.Request(base + "/internal/serving-graph/" + path,
                              data=json.dumps(data).encode() if data else None,
                              headers={"Content-Type": "application/json", "X-OpenRec-Token": token})
        with opener.open(req, timeout=8) as response:
            result = json.load(response)
        if result.get("status") is False:
            raise ValueError("rejected publication")
        return result.get("data", result)

    def synced(base, revision):
        state = call(base)
        return state["synchronized"] and state["current"] == state["desired"] == revision

    def serving(base):
        with opener.open(base + "/ready", timeout=4) as response:
            if not json.load(response)["ready"]:
                return False
        for target, query in (("item", "item"), ("user", "CN")):
            doc = {"requestId": secrets.token_hex(10), "body": {
                "userId": "user_0", "scene": "scene_0", "size": 12, "type": "click",
                "debug": True, "params": {"query": query, "ab": "default"}}}
            req = request.Request(base + "/api/recommend/" + target, data=json.dumps(doc).encode(),
                                  headers={"Content-Type": "application/json"})
            with opener.open(req, timeout=8) as response:
                payload = json.load(response)
            rows = (payload.get("data") or {}).get("results")
            if not payload.get("status") or not rows or any(row.get("rankScore") is None for row in rows):
                return False
        return True

    def outbox_recovery(first, revision, cohort, identity):
        compose("exec", "-T", "kafka", "kafka-topics.sh", "--bootstrap-server", "kafka:9092",
                "--create", "--topic", "experiment", "--partitions", "1", "--replication-factor", "1")
        compose("stop", "-t", "10", "kafka")
        _, sample = ha_checks.attribution_requests(first, cohort, identity, ["user_0"])[0]
        wait_for("decision and outcome retained while Kafka is down", lambda: call(first, "facts")["pending"] == 2)
        compose("kill", "-s", "SIGKILL", "rec-server")
        restart_one("rec-server")
        first = endpoint("rec-server")
        wait_for("outbox survives a hard restart", lambda:
                 synced(first, revision) and call(first, "facts")["pending"] == 2)
        compose("start", "kafka")
        wait_for("Kafka acknowledged both facts", lambda: call(first, "facts")["pending"] == 0, 130)
        events = compose("exec", "-T", "kafka", "kafka-console-consumer.sh",
                         "--bootstrap-server", "kafka:9092", "--topic", "experiment", "--from-beginning",
                         "--max-messages", "2", "--timeout-ms", "20000", capture=True)
        facts = [json.loads(line) for line in events.splitlines() if line.startswith("{")]
        if ({row["kind"] for row in facts} != {"decision", "outcome"} or
                {row["traceId"] for row in facts} != {sample["traceId"]} or
                any(row["requestId"] != sample["requestId"] for row in facts) or call(first, "facts")["lost"]):
            raise RuntimeError("experiment fact replay mismatch")
        print("PASS Kafka replay preserved request ID, trace and outcome")

    def restart_one(service):
        # Compose start can restart one-shot dependencies including the fixture import.
        stopped = compose("ps", "-a", "-q", service, capture=True)
        subprocess.run(["docker", "start", stopped], check=True, stdout=subprocess.DEVNULL)

    def terminate(*_):
        raise SystemExit(143)

    signal.signal(signal.SIGTERM, terminate)
    try:
        compose("up", "-d")
        first, peer, gateway = map(endpoint, ("rec-server", "rec-server-peer", "gateway"))
        wait_for("bootstrap", lambda: all(synced(url, 1) for url in (first, peer, gateway)), 100)
        call(gateway, "experiments", {"name": "first"})
        wait_for("publish and synchronize", lambda: synced(peer, 2) and synced(first, 2))
        if FULL:
            wait_for("ranked item and user responses on both replicas",
                     lambda: all(serving(url) for url in (first, peer, gateway)), 160)
        expected = call(first, "plans")
        if expected != call(peer, "plans"):
            raise RuntimeError("replicas disagree on experiment catalog")
        compose("stop", "-t", "5", "postgresql")
        if call(gateway, "plans") != expected:
            raise RuntimeError("verified catalog changed during database outage")
        try:
            call(gateway, "experiments", {"name": "rejected"})
        except error.HTTPError as exc:
            if exc.code != 503:
                raise
        except ValueError:
            pass
        else:
            raise RuntimeError("publication acknowledged without database")
        if FULL:
            wait_for("ranked responses during database outage", lambda: serving(gateway))
        compose("start", "postgresql")
        wait_for("database recovery", lambda: compose(
            "exec", "-T", "postgresql", "pg_isready", "-d", "openrec", "-U", "openrec", capture=True
        ).endswith("accepting connections"))
        compose("kill", "-s", "SIGKILL", "rec-server")
        wait_for("control traffic failover", lambda: call(gateway, "plans") == expected)
        if FULL:
            wait_for("ranked responses after JVM crash", lambda: serving(gateway))
            compose("kill", "-s", "SIGKILL", "rank-engine")
            wait_for("ranked responses after rank-engine crash", lambda: serving(gateway))
        call(gateway, "experiments", {"name": "second"})
        wait_for("peer owns revision 3", lambda: synced(peer, 3))
        restart_one("rec-server")
        first = endpoint("rec-server")
        wait_for("restart restores newest revision", lambda: synced(first, 3), 90)
        if FULL:
            wait_for("restarted JVM verifies both DAGs", lambda: serving(first), 160)
        if call(first, "plans") != call(peer, "plans"):
            raise RuntimeError("restarted replica returned another catalog")
        revision = ha_checks.publish_competing_snapshots([first, peer], token, wait_for)
        if FULL:
            restart_one("rank-engine")
            wait_for("restarted rank engine healthy", lambda: json_api(endpoint("rank-engine", "8123") + "/health"))
            experiment = verify_publications(first, peer, gateway, revision)
            outbox_recovery(first, *experiment)
        print("PASS shared runtime, rejected writes, crash recovery and gateway failover")
    except Exception:
        compose("logs", "--tail", "15")
        raise
    finally:
        compose("down", "-v", "--timeout", "5")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
