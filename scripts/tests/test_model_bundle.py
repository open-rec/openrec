"""Test bootstrap packaging without downloading models or running training."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("bundle", ROOT / "model/bundle.py")
bundle = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bundle)


class ModelBundleTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.folder = Path(scratch.name)
        self.source = self.folder / "generated"
        self.target = self.folder / "installed"
        self.archive = self.folder / bundle.NAME

    def create(self):
        catalog = ROOT / "model/feature/catalog/feature.catalog.json"
        identity = {"catalog_version": json.loads(catalog.read_text())["catalog_version"],
                    "catalog_sha256": bundle.sha256(catalog)}
        manifest = dict(identity, schema_version=1, build_version=21, outputs={},
                        inputs={name: bundle.sha256(ROOT / "data/test" / name)
                                for name in ("user.csv", "item.csv", "event.csv")})
        for name in bundle.REQUIRED:
            path = self.source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(identity))
            manifest["outputs"][name] = bundle.sha256(path)
        (self.source / bundle.MANIFEST).write_text(json.dumps(manifest))
        (self.source / "rank/local-only").write_text("ignore")
        bundle.pack(self.source, self.folder)

    def test_install_reuses_only_validated_outputs(self):
        self.create()
        bundle.install(self.archive, self.target)
        bundle.install(self.archive, self.target)
        self.assertFalse((self.target / "rank/local-only").exists())
        self.assertTrue(bundle.valid(ROOT / "data/test", self.target))
        local = self.target / bundle.REQUIRED[0]
        local.write_text("custom")
        with self.assertRaisesRegex(ValueError, "exists"):
            bundle.install(self.archive, self.target)
        self.assertEqual(local.read_text(), "custom")

    def test_reject_checksum_and_unexpected_members_before_installing(self):
        self.create()
        with zipfile.ZipFile(self.archive, "a") as archive:
            archive.writestr("../escaped", "unsafe")
        with self.assertRaisesRegex(ValueError, "checksum"):
            bundle.install(self.archive, self.target)
        self.archive.with_suffix(".sha256").write_text(f"{bundle.sha256(self.archive)}  {bundle.NAME}")
        with self.assertRaisesRegex(ValueError, "archive entries"):
            bundle.install(self.archive, self.target)
        self.assertFalse((self.target / "escaped").exists())
        self.assertFalse((self.target / bundle.MANIFEST).exists())

    def test_compose_and_shell_resolve_the_same_bootstrap_directory(self):
        for override in ("", str(self.folder / "external models")):
            env = dict(os.environ, OPENREC_MODEL_ROOT=override, OPENREC_DATA_DIR="",
                       WORKSPACE=str(ROOT.parent))
            resolved = subprocess.check_output(
                ["bash", "-ec", 'source init/tools/init.sh; openrec_init_paths; printf %s "$OPENREC_MODEL_ROOT"'],
                cwd=ROOT, env=env, text=True)
            self.assertEqual(Path(resolved), Path(override or ROOT / "model"))
            config = subprocess.check_output(
                ["docker", "compose", "-f", "deploy/cluster/docker-compose.yml", "config", "--format", "json"],
                cwd=ROOT, env=env, text=True)
            rank = json.loads(config)["services"]["rank-engine"]
            binds = rank["volumes"]
            models = [v for v in binds if v["target"] == "/bootstrap-models"]
            self.assertEqual([(v["source"], v["read_only"]) for v in models], [(resolved, True)])
            self.assertEqual(rank["environment"]["RANK_BOOTSTRAP_ROOT"], "/bootstrap-models")

    def test_rank_engine_owns_model_selection(self):
        for path in ("", str(self.folder / "custom defaults.yaml")):
            env = dict(os.environ, RANK_MODEL_CONFIG=path, ITEM_MODEL_TYPE="lightgbm",
                       USER_MODEL_TYPE="fm", OPENREC_REPLAY_RANK_MODEL="", MODEL_TYPE="",
                       MODEL_PATH="", USER_MODEL_PATH="")
            config = subprocess.check_output(
                ["docker", "compose", "-f", "deploy/cluster/docker-compose.yml", "config", "--format", "json"],
                cwd=ROOT, env=env, text=True)
            rank = json.loads(config)["services"]["rank-engine"]
            settings = rank["environment"]
            self.assertEqual(settings["ITEM_MODEL_TYPE"], "lightgbm")
            self.assertEqual(settings["USER_MODEL_TYPE"], "fm")
            self.assertFalse(settings["MODEL_PATH"] or settings["USER_MODEL_PATH"] or settings["MODEL_TYPE"])
            mount = next(v for v in rank["volumes"] if v["target"] == settings["RANK_MODEL_CONFIG"])
            self.assertEqual(Path(mount["source"]), Path(path or ROOT.parent / "rank-engine/conf/models.yaml"))
            self.assertTrue(mount["read_only"])
