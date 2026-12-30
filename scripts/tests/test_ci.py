"""CI must preserve the accepted candidate even on a cache miss or partial rerun."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import zipfile

from scripts.ci import image_plan
from scripts.ci.verified_run import verified_run, verify_assets

ROOT = Path(__file__).resolve().parents[2]
SHA = "b" * 40
REPO = "open-rec/openrec"
BRANCH = "release/0.2.8"


class ReleaseGateTest(unittest.TestCase):
    def setUp(self):
        self.run_info = dict(id=101, head_sha=SHA, head_branch=BRANCH, head_repository={"full_name": REPO},
                             event="push", path=".github/workflows/e2e.yml", conclusion="success")
        self.quality = dict(self.run_info, path=".github/workflows/quality.yml", id=99)

    def test_only_complete_acceptance_for_the_release_sha(self):
        for event in ("workflow_dispatch", "push"):
            runs = [self.quality, dict(self.run_info, event=event)]
            self.assertEqual(101, verified_run(runs, REPO, BRANCH, SHA))
        for change in (dict(head_sha="a" * 40), dict(head_branch="master"), dict(event="pull_request"),
                       dict(head_repository={"full_name": "fork/openrec"}), dict(head_repository=None),
                       dict(path=".github/workflows/cluster-e2e.yml"), dict(conclusion="cancelled")):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "dual-mode"):
                verified_run([self.quality, dict(self.run_info, **change)], REPO, BRANCH, SHA)

    def test_requires_quality_on_the_same_push(self):
        with self.assertRaisesRegex(ValueError, "Quality"):
            verified_run([dict(self.quality, event="pull_request"), self.run_info], REPO, BRANCH, SHA)

    def test_missing_expired_or_empty_archives_block_publication(self):
        names = ["workspace-" + SHA, "images-standalone", "images-stream", "images-storage",
                 "images-training", "images-cpu"]
        assets = [dict(name=name, expired=False, size_in_bytes=42) for name in names]
        verify_assets(assets, SHA)
        for bad in (assets[:-1], [dict(assets[0], name="workspace-old"), *assets[1:]],
                    [dict(assets[0], expired=True), *assets[1:]], [*assets[:-1], dict(assets[-1], size_in_bytes=0)]):
            with self.assertRaisesRegex(ValueError, "Missing or expired"):
                verify_assets(bad, SHA)


class BuildTest(unittest.TestCase):
    def test_workspace_timestamp_survives_spark_zip_packaging(self):
        # Spark's image builds a Python ZIP from the extracted release archive.
        recipe = (ROOT / "scripts/release/package-workspace.sh").read_text()
        mtime, = [word for word in recipe.split() if word.startswith("--mtime=")]
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            (base / "algorithm").mkdir()
            (base / "algorithm/job.py").write_text("pass\n")
            subprocess.run(["tar", mtime, "-cf", "workspace.tar", "algorithm"], cwd=base, check=True)
            work = base / "unpacked"
            work.mkdir()
            subprocess.run(["tar", "-xf", "../workspace.tar"], cwd=work, check=True)
            archive = shutil.make_archive(str(base / "rec-algorithm"), "zip", root_dir=work)
            with zipfile.ZipFile(archive) as bundle:
                self.assertEqual(b"pass\n", bundle.read("algorithm/job.py"))

    def test_bake_preserves_compose_contexts_and_builds_spark_first(self):
        catalog = {name: {"image": name + ":v1", "build": {"context": "/" + name}}
                   for group in image_plan.GROUPS.values() for name in group}
        catalog["rank-engine"]["build"].update(dockerfile="docker/Dockerfile.cpu",
                                               additional_contexts={"algorithm": "/rec-algorithm"})
        caches = set()
        for group in image_plan.GROUPS:
            plan = image_plan.plan(group, catalog, cache=True)
            self.assertEqual(plan["group"]["default"]["targets"], list(plan["target"]))
            for name, target in plan["target"].items():
                self.assertEqual([catalog[name]["image"]], target["tags"])
                key, = target["cache-from"]
                self.assertNotIn(key, caches)
                caches.add(key)
        local = image_plan.plan("cpu", catalog)["target"]["rank-engine"]
        self.assertNotIn("cache-to", local)
        self.assertEqual("docker/Dockerfile.cpu", local["dockerfile"])
        self.assertEqual("/rec-algorithm", local["contexts"]["algorithm"])
        runner = image_plan.plan("training", catalog)["target"]["rec-algorithm-runner"]
        self.assertEqual("target:spark-master", runner["contexts"][runner["args"]["SPARK_IMAGE"]])

    def test_summary_preserves_failure_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            summary = Path(tmp) / "summary"
            result = subprocess.run([ROOT / "scripts/ci/timed.sh", "probe", "bash", "-c", "exit 17"],
                                    env=dict(os.environ, GITHUB_STEP_SUMMARY=str(summary)), capture_output=True)
            self.assertEqual(17, result.returncode)
            self.assertIn("exit 17", summary.read_text())

    def test_shallow_checkout_supports_branch_tag_and_exact_commit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "openrec"
            (root / "scripts/release").mkdir(parents=True)
            (root / "release").mkdir()
            script = "scripts/release/checkout-components.sh"
            shutil.copy2(ROOT / script, root / script)
            origin = Path(tmp) / "origin"
            origin.mkdir()

            def git(repo, *args):
                return subprocess.check_output(["git", "-C", repo, *args], text=True).strip()

            git(origin, "init", "-q", "-b", "develop")
            for _ in range(2):
                git(origin, "-c", "user.name=CI", "-c", "user.email=ci@example.org",
                    "-c", "commit.gpgsign=false", "commit", "-q", "--allow-empty", "-m", "fixture")
            git(origin, "-c", "tag.gpgsign=false", "tag", "v0.2.8", "HEAD~1")
            refs = {"sha": git(origin, "rev-parse", "HEAD~1"), "tag": "v0.2.8", "branch": "develop"}
            components = {key: dict(repository=origin.as_uri(), ref=ref) for key, ref in refs.items()}
            (root / "release/openrec.json").write_text(json.dumps(dict(components=components)))
            subprocess.run([root / script], check=True, capture_output=True,
                           env=dict(os.environ, OPENREC_SHALLOW="true", OPENREC_COMPONENTS=""))
            for name, ref in refs.items():
                repo = root.parent / name
                self.assertEqual(git(origin, "rev-parse", ref), git(repo, "rev-parse", "HEAD"))
                self.assertEqual("1", git(repo, "rev-list", "--count", "HEAD"))
            self.assertEqual(refs["sha"], git(root.parent / "tag", "rev-parse", "v0.2.8"))
