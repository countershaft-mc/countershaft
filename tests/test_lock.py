import json
from unittest import mock

from countershaft import lock
from countershaft.project import PackError

from .support import JAR, MOD, ProjectTestCase

VERSION = {
    "id": MOD["version_id"],
    "project_id": MOD["project_id"],
    "version_number": MOD["version_number"],
    "game_versions": ["1.21.1"],
    "loaders": ["neoforge"],
    "files": [{"url": MOD["download"], "size": MOD["size"], "hashes": {"sha1": MOD["sha1"], "sha512": MOD["sha512"]}}],
    "dependencies": [],
}
INFO = {
    "id": MOD["project_id"],
    "slug": MOD["slug"],
    "title": MOD["title"],
    "client_side": "required",
    "server_side": "required",
    "license": {"id": "MIT"},
}


class LockTest(ProjectTestCase):
    def mods_folder(self):
        folder = self.temporary / "mods"
        folder.mkdir()
        (folder / MOD["filename"]).write_bytes(JAR)
        return folder

    def fake_api(self, version):
        def api(path, payload=None):
            return {MOD["sha512"]: version} if path == "version_files" else [INFO]

        return mock.patch.object(lock, "api", side_effect=api)

    def test_folder_resolves_to_its_modrinth_download(self):
        with self.fake_api(VERSION):
            result = lock.update_lock(self.project, self.mods_folder())
        self.assertEqual(result, {"mods": 1, "added": [], "removed": [], "updated": []})
        self.assertEqual(json.loads((self.root / "mods.lock.json").read_text())["mods"], [MOD])

    def test_other_game_version_is_refused(self):
        with self.fake_api({**VERSION, "game_versions": ["1.20.1"]}), self.assertRaisesRegex(PackError, "1.21.1"):
            lock.update_lock(self.project, self.mods_folder())
