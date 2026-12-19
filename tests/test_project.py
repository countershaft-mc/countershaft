import copy
import json
import subprocess
from unittest.mock import patch

from countershaft.project import PackError, check_version, dev_version, load_project

from .support import ProjectTestCase


class ProjectTests(ProjectTestCase):
    def test_loads_pack_definition(self):
        self.assertEqual(self.project.slug, "countershaft")
        self.assertEqual(self.project.version, "1.2.0")
        self.assertEqual(self.project.known_server_errors, ("Harmless/KNOWN",))
        self.assertEqual(self.project.archive().name, "countershaft-1.2.0.mrpack")

    def test_versions_must_be_semantic(self):
        for version in ["1.2.0", "1.2.0-beta.1", "0.1.0+dev.abc1234"]:
            self.assertEqual(check_version(version), version)
        for version in ["1.2", "v1.2.0", "01.2.0", "1.2.0-"]:
            with self.subTest(version=version), self.assertRaises(PackError):
                check_version(version)

    def test_lock_rejects_bad_paths_downloads_and_missing_dependencies(self):
        original = json.loads((self.root / "mods.lock.json").read_text())
        for key, value in [
            ("filename", "../outside.jar"),
            ("download", "https://example.com/mod.jar"),
            ("sha1", "not-a-hash"),
            ("client_side", "sometimes"),
        ]:
            lock = copy.deepcopy(original)
            lock["mods"][0][key] = value
            with self.subTest(key=key), self.assertRaises(PackError):
                load_project(self.root, lock=lock)
        lock = copy.deepcopy(original)
        lock["mods"][0]["dependencies"] = [{"dependency_type": "required", "project_id": "absent"}]
        with self.assertRaisesRegex(PackError, "isn't locked"):
            load_project(self.root, lock=lock)

    def test_pack_definition_needs_its_fields(self):
        toml = self.root / "pack.toml"
        toml.write_text(toml.read_text().replace("java = 21", 'java = "21"'))
        with self.assertRaisesRegex(PackError, "game.java"):
            load_project(self.root)


class DevVersionTests(ProjectTestCase):
    def git(self, *args):
        subprocess.run(
            ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", *args],
            cwd=self.root,
            check=True,
            capture_output=True,
        )

    def test_without_git_the_build_is_marked_dev(self):
        with patch("countershaft.project.subprocess.run", side_effect=OSError):
            self.assertEqual(dev_version(self.project), "1.2.0+dev")

    def test_tagged_clean_checkout_gets_the_plain_version(self):
        self.git("init", "-q")
        self.git("add", ".")
        self.git("commit", "-qm", "initial")
        self.assertRegex(dev_version(self.project), r"^1\.2\.0\+dev\.[0-9a-f]{7}$")
        self.git("tag", "v1.2.0")
        self.assertEqual(dev_version(self.project), "1.2.0")
        (self.root / "pack/options.txt").write_text("changed\n")
        self.assertRegex(dev_version(self.project), r"^1\.2\.0\+dev\.[0-9a-f]{7}\.dirty$")
