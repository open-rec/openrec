"""Run both launchers against disposable, offline service doubles."""
import fcntl
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]


class StartupTest(unittest.TestCase):
    def test_unified_launchers_resolve_outside_checkout_and_reject_invalid_options(self):
        with tempfile.TemporaryDirectory() as tmp:
            for command in ("start", "stop"):
                entry = ROOT / "deploy" / f"{command}.sh"
                self.assertTrue(os.access(entry, os.X_OK))
                for mode in ("standalone", "cluster"):
                    for option, expected in (("--help", 0), ("--invalid", 2)):
                        with self.subTest(command=command, mode=mode, option=option):
                            result = subprocess.run([entry, mode, option], cwd=tmp, text=True,
                                                    capture_output=True, timeout=5)
                            self.assertEqual(result.returncode, expected, result.stdout + result.stderr)
                for args in [[], ["unknown"], ["../cluster"]]:
                    result = subprocess.run([entry, *args], cwd=tmp, text=True, capture_output=True, timeout=5)
                    self.assertEqual(result.returncode, 2)
                    self.assertIn("standalone|cluster", result.stderr)

    def test_stop_ignores_recycled_web_pid(self):
        with tempfile.TemporaryDirectory() as tmp, subprocess.Popen(["sleep", "15"]) as unrelated:
            try:
                pid_file = Path(tmp) / "web.pid"
                pid_file.write_text(str(unrelated.pid))
                result = subprocess.run(["bash", "-ec", 'source "$1"; openrec_stop_web', "test",
                                         ROOT / "deploy/common/stop-web.sh"], cwd=tmp,
                                        env=dict(os.environ, STATE_DIR=tmp, BUILD_DIR=tmp),
                                        text=True, capture_output=True, timeout=5)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("stale", result.stderr)
                self.assertFalse(pid_file.exists())
                self.assertIsNone(unrelated.poll())
            finally:
                unrelated.terminate()

    def launch(self, containers="", listener="", fail_at="up", web_pid=None, locked=False,
               mode="cluster", extra=(), embedding=False):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "openrec"
            launcher = root / "deploy" / mode
            launcher.mkdir(parents=True)
            shutil.copy2(ROOT / "deploy" / mode / "start.sh", launcher / "start.sh")
            shutil.copy2(ROOT / "deploy/start.sh", root / "deploy/start.sh")
            shutil.copytree(ROOT / "deploy/common", root / "deploy/common")
            (root / "scripts/lib").mkdir(parents=True)
            if web_pid is not None:
                (launcher / ".runtime").mkdir()
                (launcher / ".runtime/web.pid").write_text(str(web_pid))

            def script(name, body):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("#!/bin/bash\n" + body + "\n")
                path.chmod(0o755)

            script("scripts/runtime/doctor.py", "pass")
            script("scripts/lib/java.sh", "openrec_setup_java() { JAVA=java; }")
            script("scripts/lib/maven-repository.sh", "openrec_setup_maven_repository() { :; }")
            script("deploy/common/local-source.sh",
                   'openrec_start_local_source() { echo "local $*" >> "$CALLS"; }')
            script("bin/mvn", 'echo "mvn $*" >> "$CALLS"')
            script("bin/rsync", "exit 0")
            script("bin/nohup", 'echo "web $*" >> "$CALLS"')
            script("bin/curl", """
if [[ "$*" == *12345* ]]; then
  for i in {1..50}; do grep -q '^web ' "$CALLS" && exit 0; sleep .02; done
  exit 1
fi""")
            for name in ("verify_embedding", "wait-recommendation-ready"):
                script("scripts/runtime/" + name + ".py",
                       'import os, sys\nwith open(os.environ["CALLS"], "a") as log:\n'
                       f'    print("{name}", *sys.argv[1:], file=log)')
            script("bin/docker", """
case "$1 $2" in
  "compose version") exit 0 ;;
  "ps --format") if ! grep -q "^stop" "$CALLS"; then echo "$CONTAINERS"; fi ;;
  "exec spark-master")
    if [[ "$3 $4" == "test -f" ]]; then exit 1; fi
    if [[ "$3" == cat ]]; then echo 1234; fi ;;
  "exec elasticsearch") echo fixture ;;
  "compose -f") if [[ "$4" == up ]]; then echo "apps $*" >> "$CALLS"; else echo diagnostics >> "$CALLS"; fi ;;
  *) echo diagnostics >> "$CALLS" ;;
esac""")
            script("deploy/" + mode + "/init.sh", """
port_in_use() { [[ "$1" == "$LISTENER" ]]; }
openrec_prepare_init() {
  smoke_user=user smoke_scene=scene smoke_item_query=item smoke_user_query=user
  OPENREC_DATA_DIR=data OPENREC_MODEL_ROOT=model OPENREC_FIXTURE_INPUT=false
  echo prepare >> "$CALLS"
  [[ "$FAIL_AT" != prepare ]]
}
wait_for_hiveserver2() { :; }
openrec_initialize() { echo initialize >> "$CALLS"; }
openrec_verify_custom_data() { echo "verify $*" >> "$CALLS"; }""")
            script("deploy/platform/platform.sh", """
echo "$*" >> "$CALLS"
[[ "$2" != "$FAIL_AT" ]] || exit 17""")
            script("deploy/cluster/stop.sh", 'echo "stop$*" >> "$CALLS"')
            calls = root / "calls"
            calls.touch()
            env = dict(PATH=f'{root / "bin"}:{os.environ["PATH"]}', CALLS=str(calls),
                       CONTAINERS=containers, LISTENER=listener, FAIL_AT=fail_at,
                       OPENREC_STANDALONE_CPUSET="", OPENREC_REPLAY_EPOCH_SECONDS="1",
                       EMBEDDING_ENABLED=str(embedding).lower())
            fd = os.open(root, os.O_RDONLY)
            try:
                if locked:
                    fcntl.flock(fd, fcntl.LOCK_EX)
                result = subprocess.run(["bash", "deploy/start.sh", mode, *extra], cwd=root, env=env,
                                        capture_output=True, text=True, timeout=10)
            finally:
                os.close(fd)
            if fail_at:
                self.assertNotEqual(result.returncode, 0, result.stdout)
            else:
                self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            return result, calls.read_text().splitlines()

    @unittest.skipUnless(shutil.which("flock"), "flock unavailable")
    def test_concurrent_start_does_not_interrupt_the_first(self):
        for mode in ("standalone", "cluster"):
            with self.subTest(mode=mode):
                result, calls = self.launch(locked=True, mode=mode)
                self.assertIn("already in progress", result.stderr)
                self.assertEqual(calls, [])

    def test_conflict_does_not_touch_models_or_running_services(self):
        for project, owner, advice in [
            ("openrec-cluster-apps", "Cluster", "deploy/stop.sh cluster --keep-platform"),
            ("openrec-standalone-apps", "Standalone", "deploy/stop.sh standalone"),
            ("other-project", "container", "other-server"),
        ]:
            with self.subTest(project=project):
                result, calls = self.launch(f"other-server|{project}|0.0.0.0:13579->8080/tcp")
                self.assertIn("13579", result.stderr)
                self.assertIn(owner, result.stderr)
                self.assertIn(advice, result.stderr)
                self.assertEqual(calls, [])

    def test_non_docker_ports_do_not_suggest_stopping_cluster(self):
        for port in ("13579", "12345", "8123", "8095"):
            with self.subTest(port=port):
                result, calls = self.launch(listener=port)
                self.assertIn("sport = :" + port, result.stderr)
                self.assertNotIn("stop.sh", result.stderr)
                self.assertEqual(calls, [])

    def test_running_web_demo_and_partial_cluster_are_left_alone(self):
        for options in (dict(web_pid=os.getpid()), dict(containers="runner|openrec-cluster-apps|")):
            with self.subTest(options=options):
                _, calls = self.launch(**options)
                self.assertEqual(calls, [])

    def test_model_or_build_failure_never_runs_cleanup(self):
        for stage, expected in (("prepare", ["prepare"]), ("build", ["prepare", "cluster build"])):
            with self.subTest(stage=stage):
                _, calls = self.launch("other|other|0.0.0.0:9000->13579/tcp, :::13579->13579/udp",
                                       fail_at=stage)
                self.assertEqual(calls, expected)

    def test_failed_platform_start_collects_logs_and_preserves_existing_platform(self):
        for containers, expected in (("", "stop"), ("redis|openrec-bigdata|", "stop--keep-platform")):
            with self.subTest(containers=containers):
                result, calls = self.launch(containers)
                self.assertEqual(result.returncode, 17)
                self.assertEqual(calls[:3], ["prepare", "cluster build", "cluster up"])
                self.assertIn("diagnostics", calls)
                self.assertEqual([call for call in calls if call.startswith("stop")], [expected])

    def test_standalone_rejects_conflicts_before_data_or_platform_changes(self):
        for args in (dict(listener="8095"), dict(web_pid=os.getpid()),
                     dict(containers="other|external|[::]:13579->8080/tcp")):
            with self.subTest(args=args):
                _, calls = self.launch(mode="standalone", **args)
                self.assertEqual(calls, [])

    def test_standalone_switch_keeps_platform_and_rechecks_ports(self):
        cluster = "rec-server|openrec-cluster-apps|0.0.0.0:13579->13579/tcp"
        _, calls = self.launch(cluster, mode="standalone")
        self.assertEqual(calls, ["stop--keep-platform", "prepare", "standalone up"])
        _, calls = self.launch(cluster, mode="standalone", listener="13579")
        self.assertEqual(calls, ["stop--keep-platform"])

    def test_reuse_does_not_build_the_cluster_platform(self):
        _, calls = self.launch(extra=("--reuse-images", "--local"))
        self.assertEqual(calls[:2], ["prepare", "cluster up"])

    def test_each_mode_starts_only_its_own_components(self):
        for mode in ("standalone", "cluster"):
            with self.subTest(mode=mode):
                result, calls = self.launch(mode=mode, fail_at="")
                self.assertIn("recommendation chain is ready", result.stdout)
                self.assertIn(f"{mode} smoke", calls)
                self.assertEqual(sum(line.startswith("mvn ") for line in calls), 5 if mode == "cluster" else 4)
                self.assertEqual(any("-pl spark" in line for line in calls), mode == "cluster")
                apps, = (line for line in calls if line.startswith("apps "))
                self.assertIn("up -d --build --wait", apps)
                self.assertEqual("--wait-timeout 300" in apps, mode == "cluster")
                readiness, = (line for line in calls if line.startswith("wait-recommendation-ready "))
                self.assertIn("--target item --target user", readiness)
                self.assertLess(calls.index("initialize"), calls.index(apps))
                self.assertLess(calls.index(apps), calls.index(readiness))
                self.assertEqual(calls[-2], "verify " + mode)
                self.assertIn("--server.port=12345", calls[-1])
                self.assertEqual("--demo.exposure-mode=viewport" in calls[-1], mode == "cluster")
                self.assertFalse(any("vllm" in line for line in calls))

    def test_reuse_starts_local_source_and_verifies_embeddings_without_building_images(self):
        for mode in ("standalone", "cluster"):
            with self.subTest(mode=mode):
                _, calls = self.launch(mode=mode, fail_at="", extra=("--reuse-images",), embedding=True)
                self.assertIn(f"local {mode}", calls)
                self.assertIn(f"{mode} up vllm", calls)
                self.assertIn(f"{mode} smoke vllm", calls)
                self.assertIn("verify_embedding --items data/item.csv --vectors "
                              "model/recall/item/item_title_emb.csv", calls)
                self.assertFalse(any(" build" in line or line.startswith("apps ") for line in calls))
