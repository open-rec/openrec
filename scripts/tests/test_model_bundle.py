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
        manifest = dict(identity, schema_version=1, build_version=20, outputs={},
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
                ["docker", "compose", "-f", "cluster/docker-compose.yml", "config", "--format", "json"],
                cwd=ROOT, env=env, text=True)
            binds = json.loads(config)["services"]["rank-engine"]["volumes"]
            models = [v for v in binds if v["target"] == "/bootstrap-models"]
            self.assertEqual([(v["source"], v["read_only"]) for v in models], [(resolved, True)])
