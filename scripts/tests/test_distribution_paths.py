"""Regression coverage for relocated workflow entry points and release packaging."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tarfile
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
WORKSPACE = ROOT.parent


class DistributionPathsTest(unittest.TestCase):
    def test_isolated_java_build_preserves_shared_sdk_fixtures(self):
        with tempfile.TemporaryDirectory() as temporary:
            workspace = Path(temporary)
            root = workspace / "openrec"
            for name in ("scripts/ci", "scripts/lib", "init", "web"):
                (root / name).mkdir(parents=True)
            for name in ("rec-server", "sdk/java-client", "sdk/testdata", "data-processor"):
                (workspace / name).mkdir(parents=True)
            for name in ("rec-server/pom.xml", "sdk/java-client/pom.xml", "data-processor/pom.xml"):
                (workspace / name).touch()
            fixture = '{"data":{"results":[]}}\n'
            (workspace / "sdk/testdata/recommend-item.json").write_text(fixture)
            shutil.copy2(ROOT / "scripts/ci/build-components.sh", root / "scripts/ci/build-components.sh")
            (root / "scripts/lib/java.sh").write_text("openrec_setup_java() { :; }\n")
            # Execute the real staging commands, replacing only Maven execution.
            (root / "scripts/lib/maven.sh").write_text('''run_maven() {
  case "$2" in
    */rec-server/pom.xml)
      mkdir -p "${BUILD_ROOT}/rec-server/contrib/target"
      touch "${BUILD_ROOT}/rec-server/contrib/target/rec-contrib-0.2.7.jar" ;;
    */sdk/java-client/pom.xml)
      (cd "$(dirname "$2")" && cmp ../testdata/recommend-item.json "${WORKSPACE}/sdk/testdata/recommend-item.json") ;;
  esac
}
''')
            result = subprocess.run(["bash", str(root / "scripts/ci/build-components.sh")],
                                    cwd=temporary, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            self.assertTrue((root / ".runtime/ci-build/data-processor/pom.xml").is_file())
            self.assertEqual((root / ".runtime/ci-build/sdk/testdata/recommend-item.json").read_text(), fixture)

    def test_only_deploy_owns_launchers(self):
        # Older checkouts may have ignored logs or build outputs in the old directories.
        for entry in ("standalone/start.sh", "standalone/stop.sh", "cluster/start.sh",
                      "cluster/stop.sh", "platform/platform.sh"):
            self.assertFalse((ROOT / entry).exists())
            self.assertTrue((ROOT / "deploy" / entry).is_file())

    def test_workflow_local_entry_points_resolve_from_working_directory(self):
        references = 0
        for workflow in (ROOT / ".github/workflows").glob("*.yml"):
            # These workflows declare working-directory before run in each step.
            # Inspect local source entry points without executing workflow commands.
            cwd = ROOT
            for line in workflow.read_text().splitlines():
                if line.lstrip().startswith("- name:"):
                    cwd = ROOT
                match = re.match(r"\s*working-directory:\s*(\S+)", line)
                if match:
                    value = match.group(1)
                    self.assertTrue(value == "openrec" or value.startswith("openrec/"), value)
                    cwd = WORKSPACE if value == "openrec" else WORKSPACE / value.removeprefix("openrec/")
                    self.assertTrue(cwd.is_dir(), str(cwd))
                for entry in re.findall(r"(?:\./)?(?:scripts|openrec|deploy|bigdata-platform)/[\w/.-]+\.(?:sh|py|yml)\b", line):
                    # Cache keys are relative to GITHUB_WORKSPACE even after a run step.
                    path = (WORKSPACE / entry.removeprefix("openrec/") if entry.startswith("openrec/openrec/")
                            else cwd / entry)
                    self.assertTrue(path.is_file(), f"{workflow.name}: {path}")
                    if path.suffix == ".sh":
                        # Bash reads sourced libraries and executes standalone commands.
                        access = os.R_OK if line.strip() == f"source {entry}" else os.X_OK
                        self.assertTrue(os.access(path, access), str(path))
                    references += 1
            if "uses: ./.github/workflows/e2e.yml" in workflow.read_text():
                self.assertTrue((workflow.parent / "e2e.yml").exists())
            else:
                self.assertIn("path: openrec/openrec", workflow.read_text())
        self.assertGreaterEqual(references, 10)

    def test_release_script_packages_relocated_files_from_its_own_root(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "workspace" / "openrec"
            root.mkdir(parents=True)
            files = ["VERSION", "release/openrec.json", "scripts/release/package-release.sh",
                     "scripts/release/validate_distribution.py", "deploy/start.sh", "deploy/stop.sh",
                     "deploy/standalone/start.sh", "deploy/cluster/start.sh",
                     "deploy/standalone/stop.sh", "deploy/cluster/stop.sh",
                     "deploy/common/command.sh", "deploy/common/environment.sh", "deploy/common/build.sh",
                     "deploy/common/stop-web.sh", "deploy/common/local-source.sh", "deploy/platform/platform.sh",
                     "deploy/common/startup.sh", "deploy/cluster/airflow/dags/openrec_workflows/catalog.json",
                     "deploy/cluster/airflow/dags/openrec_workflows/__init__.py",
                     "deploy/cluster/airflow/dags/openrec_workflows/daily.py",
                     "deploy/standalone/docker-compose.yml", "deploy/cluster/docker-compose.yml",
                     "deploy/cluster/verify/feature_parity.sh", "deploy/platform/monitoring.yml",
                     "web/src/main/resources/static/js/features/recommendation.js",
                     "web/src/main/resources/static/css/responsive.css", "init/tools/ensure-model-artifacts.sh"]
            for name in files:
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(ROOT / name, target)
            # Test immutable packaging independently of the development branch refs.
            manifest_path = root / "release/openrec.json"
            manifest = json.loads(manifest_path.read_text())
            for component in manifest["components"].values():
                component["ref"] = "a" * 40
            manifest_path.write_text(json.dumps(manifest))
            (root / "README.md").write_text("# Packaging fixture\n")
            def git(*args):
                subprocess.run(["git", "-C", str(root), *args], check=True,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            git("init", "-q")
            git("add", ".")
            git("-c", "user.name=Test", "-c", "user.email=test@invalid", "-c", "commit.gpgsign=false",
                "commit", "-qm", "packaging fixture")
            result = subprocess.run(["bash", str(root / "scripts/release/package-release.sh")],
                                    cwd=temporary, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            version = (root / "VERSION").read_text().strip()
            archive = root / "dist" / f"openrec-{version}.tar.gz"
            checksum = root / "dist" / f"openrec-{version}.sha256"
            self.assertEqual(checksum.read_text().split()[0], hashlib.sha256(archive.read_bytes()).hexdigest())
            with tarfile.open(archive) as bundle:
                names = set(bundle.getnames())
                for name in files:
                    self.assertIn(f"openrec-{version}/{name}", names)
                self.assertFalse(any("example_cluster" in name or "example_standalone" in name for name in names))
