"""Test the public release gate without a token, network or sibling repositories."""

import base64
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("organization", ROOT / "scripts/release/organization.py")
org = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(org)


class OrganizationReleaseTest(unittest.TestCase):
    def test_workspace_release_instructions(self):
        for version in ("0.2.6", "0.2.7", "0.2.8", "0.2.10"):
            block = org.release_block(version, {"en": "Highlights"}, "en")
            if version in ("0.2.6", "0.2.7"):
                self.assertIn("git clone --branch v" + version, block)
            else:
                self.assertIn("openrec-workspace-" + version, block)
                self.assertIn('curl -fLO "$base/$name.tar.gz"', block)
                self.assertIn('sha256sum --check "$name.sha256"', block)
                self.assertIn('cd "$name"', block)
                self.assertIn("./start.sh standalone", block)

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "openrec"
        self.root.mkdir()
        self.commit = "c" * 40
        self.pin = "d" * 40
        self.manifest = {
            "version": "1.2.3", "status": "released", "contracts": {"bootstrap_artifacts": 21},
            "components": {"rec-algorithm": {"ref": self.pin}},
        }
        self.highlights = {"version": "1.2.3", "en": "Inspect results.", "zh-CN": "查看结果。"}
        files = {
            "VERSION": "1.2.3",
            "release/openrec.json": json.dumps(self.manifest),
            "release/highlights.json": json.dumps(self.highlights),
            "model/feature/catalog/feature.catalog.json": '{"catalog_version": 7}',
            "CHANGELOG.md": "# Changelog\n\n## 1.2.3",
            "RELEASE_NOTES.md": "# OpenRec v1.2.3",
            "release/VALIDATION.md": "# OpenRec v1.2.3 validation",
            "release/COMPONENTS.md": ("# OpenRec v1.2.3 components\n"
                                      f"[algorithm](https://github.com/open-rec/rec-algorithm/tree/{self.pin})")
        }
        for name, content in files.items():
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
        self.repos = ["openrec", "rec-algorithm", "experiments", ".github"]
        start = f"[Start]({org.DIST}#quick-start) "
        self.pages = {
            ("rec-algorithm", "README.md"): start + "[Notes](RELEASE_NOTES.md) [Changes](CHANGELOG.md)",
            ("experiments", "README.md"): start + f"[Lock]({org.LOCK})",
            (".github", "README.md"): start + "[EN](profile/README.md) [ZH](profile/README.zh-CN.md)",
        }
        for (name, path), lang in org.PAGES.items():
            content = org.release_block("1.2.3", self.highlights, lang)
            content += "".join(f"\n[{r}](https://github.com/open-rec/{r})" for r in self.repos)
            self.pages[name, path] = content
            file = self.root.parent / name / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(content)
        chart = chr(96) * 3 + "mermaid\nflowchart LR\n    A --> {}\n" + chr(96) * 3
        for name, path, modes in (("openrec", "deploy/standalone/README.md", ("Local",)),
                                  ("openrec", "deploy/cluster/README.md", ("Cluster", "HA")),
                                  (".github", "profile/architecture.md", ("Local", "Cluster", "HA"))):
            text = "\n".join(chart.format(mode) for mode in modes)
            self.pages[name, path] = text
            file = self.root.parent / name / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(text)
        self.lock = org.expected_lock(self.root, self.manifest, self.commit)
        self.status = "ahead"
        for target, kwargs in ((org, {"api": self.github}), (org.subprocess, {"check_output": lambda *a, **k: self.commit})):
            mock = patch.multiple(target, **kwargs)
            mock.start()
            self.addCleanup(mock.stop)

    def github(self, path):
        if path.startswith("orgs/"):
            return [{"name": name, "archived": name in ("auto-test", "model"), "default_branch": "main"}
                    for name in self.repos + ["auto-test", "model"]]
        _, owner, name, operation, ref = path.split("/", 4)
        self.assertEqual(owner, "open-rec")
        self.assertIn(name, self.repos)
        if operation == "compare":
            self.assertTrue(ref.endswith("...main?per_page=1"))
            return {"status": self.status if name == "rec-algorithm" else "identical"}
        self.assertEqual(operation, "contents")
        self.assertTrue(ref.endswith("?ref=main"))
        filename = ref.split("?")[0]
        text = json.dumps(self.lock) if (name, filename) == ("experiments", org.LOCK) else self.pages[name, filename]
        return {"content": base64.b64encode(text.encode()).decode()}

    def test_remote_accepts_pinned_ancestors_and_excludes_archives(self):
        self.assertEqual(org.audit(self.root, "remote"), [])

    def test_stale_deployment_diagram_blocks_release_and_can_be_synced(self):
        key = (".github", "profile/architecture.md")
        source = self.pages[key]
        self.pages[key] = source.replace("HA", "Stale")
        self.assertIn("deployment diagrams", org.audit(self.root, "remote")[0])
        local = self.root.parent.joinpath(*key)
        local.write_text("Keep this introduction\n" + self.pages[key])
        self.assertEqual(org.audit(self.root, "write"), [])
        self.assertEqual(local.read_text(), "Keep this introduction\n" + source)
        self.pages[key] = ""
        self.assertIn("expected Standalone", org.audit(self.root, "remote")[0])

    def test_each_stale_landing_page_blocks_publication_even_when_local_is_current(self):
        for key in org.PAGES:
            content = self.pages[key]
            with self.subTest(key=key):
                self.pages[key] = content.replace("v1.2.3", "v1.2.2")
                self.assertIn("/".join(key), org.audit(self.root, "remote")[0])
                self.pages[key] = content

    def test_missing_markers_duplicate_commands_and_missing_project_links_fail(self):
        key = (".github", "profile/README.md")
        original = self.pages[key]
        for text in (original.replace(org.END, ""), original + org.BEGIN, original + "\ngit clone --branch v1",
                     original.replace("open-rec/experiments", "open-rec/unknown")):
            self.pages[key] = text
            self.assertTrue(org.audit(self.root, "remote"))

    def test_missing_component_quick_start_and_research_pin_block_publication(self):
        self.pages["rec-algorithm", "README.md"] = "[OpenRec](https://github.com/open-rec/openrec)"
        self.pages["experiments", "README.md"] = f"[Start]({org.DIST}#quick-start)"
        failures = "\n".join(org.audit(self.root, "remote"))
        self.assertIn("rec-algorithm/README.md", failures)
        self.assertIn("#quick-start", failures)
        self.assertIn("CHANGELOG.md", failures)
        self.assertIn(org.LOCK, failures)

    def test_new_public_repo_requires_review(self):
        self.repos.append("new-project")
        with self.assertRaisesRegex(ValueError, "new-project"):
            org.audit(self.root, "remote")

    def test_experiment_lock_and_unmerged_component_block_publication(self):
        self.status = "diverged"
        self.lock["catalog_version"] += 1
        self.lock["distribution_commit"] = "a" * 40
        failures = "\n".join(org.audit(self.root, "remote"))
        for field in ("catalog_version", "distribution_commit", "rec-algorithm/main"):
            self.assertIn(field, failures)

    def test_sync_only_updates_marked_sections_and_is_repeatable(self):
        path = self.root.parent / ".github/profile/README.zh-CN.md"
        original = "Keep v0.2.3 results\n" + path.read_text()
        path.write_text(original.replace("查看结果。", "旧内容"))
        for _ in range(2):
            self.assertEqual(org.audit(self.root, "write"), [])
            self.assertEqual(path.read_text(), original)

    def test_distribution_only_checks_headings_and_revision_table(self):
        self.assertEqual(org.audit(self.root, "distribution"), [])
        (self.root / "release/COMPONENTS.md").write_text("# OpenRec v1.2.30")
        self.assertEqual(len(org.audit(self.root, "distribution")), 2)

    def candidate_api(self, path):
        if "/git/ref/heads/" in path:
            self.assertTrue(path.endswith("/heads/release/1.2.3"))
            return {"object": {"sha": self.heads[path.split("/")[2]]}}
        if "/contents/" in path:
            name = path.split("/")[2]
            expected = self.pin if name == "rec-algorithm" else self.heads[name]
            self.assertTrue(path.endswith("?ref=" + expected))
            if "/contents/VERSION?" in path:
                return {"content": base64.b64encode(self.component_version.encode()).decode()}
            path = path.split("?")[0] + "?ref=main"
        return self.github(path)

    def test_release_before_merge_reads_only_candidate_snapshots(self):
        self.heads = {"openrec": self.commit, ".github": "a" * 40, "experiments": "b" * 40,
                      "rec-algorithm": self.pin}
        self.component_version = "1.2.3"
        self.status = "diverged"
        with patch.object(org, "api", self.candidate_api):
            self.assertEqual(org.audit(self.root, "remote-release"), [])
            for name in ("rec-algorithm", "openrec"):
                previous = self.heads[name]
                self.heads[name] = "e" * 40
                with self.assertRaisesRegex(ValueError, name + "/release"):
                    org.audit(self.root, "remote-release")
                self.heads[name] = previous
            self.lock["distribution_commit"] = "a" * 40
            self.assertIn("distribution_commit", org.audit(self.root, "remote-release")[0])

    def test_reused_component_needs_ancestry_on_default_branch(self):
        self.heads = {name: self.commit for name in ("openrec", ".github", "experiments")}
        self.component_version = "1.2.2"
        with patch.object(org, "api", self.candidate_api):
            self.assertEqual(org.audit(self.root, "remote-release"), [])
            self.status = "diverged"
            with self.assertRaisesRegex(ValueError, "rec-algorithm/main"):
                org.audit(self.root, "remote-release")

    def test_gate_must_run_before_github_release(self):
        workflow = (ROOT / ".github/workflows/release.yml").read_text()
        self.assertLess(workflow.index("organization.py --remote-release"), workflow.index("softprops/action-gh-release"))
        self.assertIn("organization.py --distribution", (ROOT / "scripts/ci/validate.sh").read_text())
