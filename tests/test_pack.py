import copy
import hashlib
from http.client import IncompleteRead
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import packlib
import prism
from packlib import PackError, build, json_bytes, load_pack, verify_archive


class Fixture(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name) / "source"
        self.root.mkdir()
        for name in ["pack", "assets", "docs", "licenses"]:
            shutil.copytree(packlib.ROOT / name, self.root / name)
        for name in ["pack.toml", "mods.lock.json"]:
            shutil.copyfile(packlib.ROOT / name, self.root / name)
        self.pack = load_pack(self.root)

    def tiny_pack(self):
        self.jar = b"a small pinned upstream mod file for installer checks\n"
        mod = copy.deepcopy(self.pack.mods[0])
        mod.update(filename="fixture.jar", size=len(self.jar), project_id="fixture", version_id="fixture1",
                   sha1=hashlib.sha1(self.jar).hexdigest(), sha512=hashlib.sha512(self.jar).hexdigest(),
                   dependencies=[], download="https://cdn.modrinth.com/fixture.jar")
        (self.root / "mods.lock.json").write_bytes(json_bytes({"format": 1, "mods": [mod]}))
        self.pack = load_pack(self.root)
        self.prism = Path(self.temporary.name) / "prism"
        (self.prism / "instances").mkdir(parents=True)
        self.reuse = Path(self.temporary.name) / "reusable-mods"
        self.reuse.mkdir()
        (self.reuse / "fixture.jar").write_bytes(self.jar)
        build(self.pack)

    def install(self, reset=False):
        with patch.object(prism, "require_stopped"):
            return prism.install(self.pack, self.prism, reuse_mods=self.reuse, progress=lambda value: None, reset_config=reset)


class BuildTests(Fixture):
    def test_build_is_portable_and_reproducible(self):
        first = build(self.pack)
        archive = self.pack.archive.read_bytes()
        for path in self.root.rglob("*"):
            os.utime(path, (1000000000, 1000000000))
        second = build(self.pack)
        self.assertEqual(archive, self.pack.archive.read_bytes())
        self.assertEqual(first, second)
        self.assertEqual(first["mods"], len(self.pack.mods))
        with zipfile.ZipFile(self.pack.archive) as output:
            index = json.loads(output.read("modrinth.index.json"))
            self.assertEqual(index["name"], self.pack.meta["name"])
            self.assertFalse(any(name.endswith(".jar") or "/saves/" in name for name in output.namelist()))
            by_path = {file["path"]: file for file in index["files"]}
            for mod in self.pack.mods:
                file = by_path["mods/" + mod["filename"]]
                self.assertEqual(file["hashes"], {key: mod[key] for key in ["sha1", "sha512"]})
                self.assertEqual(file["fileSize"], mod["size"])
                self.assertEqual(file["downloads"], [mod["download"]])

    def test_changed_source_fails_check_until_rebuilt(self):
        build(self.pack)
        with (self.root / "pack/options.txt").open("a") as output:
            output.write("fov:80\n")
        with self.assertRaisesRegex(PackError, "differs from source"):
            verify_archive(self.pack, self.pack.archive)
        build(self.pack)
        verify_archive(self.pack, self.pack.archive)

    def test_handbook_is_given_once_and_can_be_recrafted(self):
        build(self.pack)
        with zipfile.ZipFile(self.pack.archive) as archive:
            prefix = "overrides/moonlight-global-datapacks/Countershaft/data/countershaft/"
            give = archive.read(prefix + "function/welcome.mcfunction").decode()
            self.assertIn('patchouli:book="patchouli:countershaft"', give)
            recipe = json.loads(archive.read(prefix + "recipe/handbook.json"))
            self.assertEqual(recipe["result"]["components"], {"patchouli:book": "patchouli:countershaft"})
            book = json.loads(archive.read("overrides/patchouli_books/countershaft/book.json"))
            self.assertTrue(book["use_resource_pack"])
            milestones = [name for name in archive.namelist() if "/advancement/milestones/" in name]
            self.assertGreater(len(milestones), 5)
            self.assertFalse(any("rewards" in json.loads(archive.read(name)) for name in milestones))

    def test_broken_handbook_links_fail_the_build(self):
        entry = self.root / "pack/resourcepack/assets/patchouli/patchouli_books/countershaft/en_us/entries/basics/broken.json"
        entry.parent.mkdir(parents=True, exist_ok=True)
        entry.write_text(json.dumps({"name": "Broken", "icon": "minecraft:stone", "category": "patchouli:basics",
                                     "pages": [{"type": "patchouli:text", "text": "See $(l:basics/nowhere)this$()."}]}))
        with self.assertRaisesRegex(PackError, "missing entry"):
            build(self.pack)
        entry.write_text(json.dumps({"name": "Broken", "icon": "minecraft:stone", "category": "patchouli:basics",
                                     "pages": [{"type": "patchouli:quest", "trigger": "countershaft:milestones/none"}]}))
        with self.assertRaisesRegex(PackError, "missing milestone"):
            build(self.pack)

    def test_unsafe_or_personal_pack_inputs_are_rejected(self):
        secret = self.root / "pack/config/local.toml"
        secret.write_text('java_path = "/Users/somebody/private/bin/java"\n')
        with self.assertRaisesRegex(PackError, "Machine-specific"):
            build(self.pack)
        secret.unlink()
        (self.root / "pack/config/linked.toml").symlink_to(self.root / "pack.toml")
        with self.assertRaisesRegex(PackError, "Symlinks cannot"):
            build(self.pack)

    def test_mod_lock_rejects_bad_paths_downloads_and_missing_dependencies(self):
        original = json.loads((self.root / "mods.lock.json").read_text())
        for key, value in [("filename", "../outside.jar"), ("download", "https://example.com/mod.jar")]:
            lock = copy.deepcopy(original)
            lock["mods"][0][key] = value
            with self.subTest(key=key), self.assertRaises(PackError):
                load_pack(self.root, mod_lock=lock)
        lock = copy.deepcopy(original)
        lock["mods"][0]["dependencies"] = [{"dependency_type": "required", "project_id": "absent"}]
        with self.assertRaisesRegex(PackError, "Missing locked dependency"):
            load_pack(self.root, mod_lock=lock)

    def test_compatibility_manifest_has_matching_item_conditions(self):
        manifest = json.loads((self.root / "pack/compatibility-patches.json").read_text())
        for record in manifest["conditional_loot_tables"]:
            path = self.root / "pack/datapack/data" / record["namespace"] / "loot_table" / (record["relative"] + ".json")
            table = json.loads(path.read_text())
            self.assertIn({"type": "neoforge:item_exists", "item": record["missing_item"]}, table["neoforge:conditions"])
        placard = json.loads((self.root / "pack/datapack/data/createdeco/recipe/placard.json").read_text())
        self.assertEqual(placard["ingredients"][1], {"item": "minecraft:white_dye"})


class InstallTests(Fixture):
    def setUp(self):
        super().setUp()
        self.tiny_pack()

    def test_install_preserves_preferences_and_personal_files_and_then_is_a_noop(self):
        first = self.install()
        instance = Path(first["instance"])
        game = instance / "minecraft"
        (game / "saves/My workshop").mkdir(parents=True)
        (game / "saves/My workshop/level.dat").write_bytes(b"personal world data")
        (game / "screenshots").mkdir()
        (game / "screenshots/photo.png").write_bytes(b"personal screenshot")
        (game / "mods/extra.jar").write_bytes(b"an unpinned extra mod")
        (game / "config/local-change.toml").write_text("local_change = true\n")
        terrain = game / "config/terralith.json"
        local_terrain = json.loads(terrain.read_text())
        local_terrain["modules"]["skylands"] = True
        terrain.write_bytes(json_bytes(local_terrain))
        options = game / "options.txt"
        options.write_text(options.read_text().replace("renderDistance:12", "renderDistance:20"))
        with (game / "options.txt").open("a") as output:
            output.write("key_key.forward:key.keyboard.up\nfov:0.4\n")
        second = self.install()
        self.assertEqual((game / "saves/My workshop/level.dat").read_bytes(), b"personal world data")
        self.assertEqual((game / "screenshots/photo.png").read_bytes(), b"personal screenshot")
        self.assertEqual([path.name for path in (game / "mods").iterdir()], ["fixture.jar"])
        self.assertIn("key_key.forward:key.keyboard.up", (game / "options.txt").read_text())
        self.assertIn("fov:0.4", (game / "options.txt").read_text())
        self.assertIn("renderDistance:20", options.read_text())
        self.assertTrue(json.loads(terrain.read_text())["modules"]["skylands"])
        self.assertTrue((game / "config/local-change.toml").is_file())
        backup = Path(second["backup"]) / "instances/Countershaft/minecraft"
        self.assertEqual((backup / "mods/extra.jar").read_bytes(), b"an unpinned extra mod")
        third = self.install()
        self.assertEqual(third["changed_paths"], 0)
        self.assertIsNone(third["backup"])

    def test_changed_presets_apply_once_and_reset_restores_all_settings(self):
        result = self.install()
        game = Path(result["instance"]) / "minecraft"
        local = game / "config/my-mod-preferences.json"
        local.write_text('{"preference": true}\n')
        options = game / "options.txt"
        options.write_text(options.read_text().replace("renderDistance:12", "renderDistance:20"))
        source = self.root / "pack/config/terralith.json"
        changed = json.loads(source.read_text())
        changed["modules"]["intro_message"] = False
        source.write_bytes(json_bytes(changed))
        removed = self.root / "pack/config/MouseTweaks.cfg"
        removed.unlink()
        build(self.pack)
        updated = self.install()
        self.assertEqual(json.loads((game / "config/terralith.json").read_text()), changed)
        self.assertTrue(local.is_file())
        self.assertFalse((game / "config/MouseTweaks.cfg").exists())
        self.assertIn("renderDistance:20", options.read_text())
        self.assertTrue((Path(updated["backup"]) / "instances/Countershaft/minecraft/config/MouseTweaks.cfg").is_file())
        reset = self.install(reset=True)
        self.assertFalse(local.exists())
        self.assertIn("renderDistance:12", options.read_text())
        self.assertTrue((Path(reset["backup"]) / "instances/Countershaft/minecraft/config/my-mod-preferences.json").is_file())
        self.assertEqual(self.install()["changed_paths"], 0)

    def test_truncated_download_retries_and_verifies_the_replacement(self):
        cache = self.root / ".cache/mods"
        cache.mkdir(parents=True)
        broken = io.BytesIO()
        broken.geturl = lambda: "https://cdn.modrinth.com/fixture.jar"
        broken.read = Mock(side_effect=IncompleteRead(b"partial", 20))
        complete = io.BytesIO(self.jar)
        complete.geturl = lambda: "https://cdn.modrinth.com/fixture.jar"
        with patch.object(prism, "urlopen", side_effect=[broken, complete]) as request:
            path, status = prism.fetch_mod(self.pack.mods[0], cache, [])
        self.assertEqual(request.call_count, 2)
        self.assertEqual(status, "downloaded")
        self.assertTrue(prism.valid_mod(path, self.pack.mods[0]))

    def test_unknown_instance_and_symlink_targets_are_rejected(self):
        target = self.prism / "instances/Countershaft"
        target.mkdir()
        (target / "personal.txt").write_text("leave me here")
        with self.assertRaisesRegex(PackError, "not owned"):
            self.install()
        self.assertEqual((target / "personal.txt").read_text(), "leave me here")
        shutil.rmtree(target)
        outside = Path(self.temporary.name) / "outside"
        outside.mkdir()
        target.symlink_to(outside, target_is_directory=True)
        with self.assertRaisesRegex(PackError, "symlink"):
            self.install()
        self.assertEqual(list(outside.iterdir()), [])

    def test_failed_swap_rolls_back_all_changed_paths(self):
        self.install()
        target = self.prism / "instances/Countershaft"
        before = {path.relative_to(target): path.read_bytes() for path in target.rglob("*") if path.is_file()}
        (self.root / "pack/config/fml.toml").write_text("maxThreads = 2\n")
        build(self.pack)
        replace = os.replace
        failed = False

        def interrupt(source, destination):
            nonlocal failed
            if not failed and ".countershaft-stage-" in str(source) and str(destination).endswith("minecraft/config"):
                failed = True
                raise OSError("simulated failure after some files were moved")
            return replace(source, destination)

        with patch.object(prism.os, "replace", side_effect=interrupt), self.assertRaisesRegex(OSError, "simulated failure"):
            self.install()
        self.assertTrue(failed)
        after = {path.relative_to(target): path.read_bytes() for path in target.rglob("*") if path.is_file()}
        self.assertEqual(before, after)
        self.assertFalse((self.prism / ".countershaft-install-pending.json").exists())

    def test_download_mismatch_never_changes_an_installed_instance(self):
        installed = self.install()
        marker = Path(installed["instance"]) / ".countershaft.json"
        before = marker.read_bytes()
        mod = self.pack.mods[0]
        (self.root / ".cache/mods" / (mod["sha512"] + ".jar")).unlink()
        (self.reuse / "fixture.jar").write_bytes(b"corrupt reuse candidate")
        (Path(installed["instance"]) / "minecraft/mods/fixture.jar").write_bytes(b"corrupt current candidate")
        response = io.BytesIO(b"bad CDN data")
        response.geturl = lambda: "https://cdn.modrinth.com/fixture.jar"
        with patch.object(prism, "urlopen", return_value=response), self.assertRaisesRegex(PackError, "Checksum or size"):
            self.install()
        self.assertEqual(marker.read_bytes(), before)
        self.assertFalse((self.prism / ".countershaft-install-pending.json").exists())

    def test_pending_crashed_transaction_is_restored(self):
        self.install()
        relative = "instances/Countershaft/minecraft/options.txt"
        target = self.prism / relative
        original = target.read_bytes()
        backup = self.prism / "backups/countershaft/crashed"
        saved = backup / relative
        saved.parent.mkdir(parents=True)
        os.replace(target, saved)
        target.write_text("incomplete installation\n")
        journal = {"instance": "Countershaft", "backup": "backups/countershaft/crashed",
                   "operations": [{"path": relative, "existed": True}]}
        (self.prism / ".countershaft-install-pending.json").write_bytes(json_bytes(journal))
        self.assertTrue(prism.recover(self.prism, "countershaft"))
        self.assertEqual(target.read_bytes(), original)
        self.assertFalse(prism.recover(self.prism, "countershaft"))

    def test_dh_local_identity_and_other_controls_survive_preset_reapplication(self):
        preset = "[client]\nenabled = true\n[server]\nenabled = false\n"
        old = preset + 'serverId = "local-id"\nserverKey = "local-key"\n'
        merged = prism.preserve_dh_identity(old, preset)
        self.assertIn('serverId = "local-id"', merged)
        self.assertEqual(merged, prism.preserve_dh_identity(merged, preset))
        options = prism.merge_options('fov:0.2\nresourcePacks:["vanilla","file/Countershaft","file/UserPack","mod_resources"]\n',
                                      'fov:0.5\nresourcePacks:["vanilla","mod_resources","file/Countershaft"]\n')
        self.assertIn('resourcePacks:["vanilla","file/UserPack","mod_resources","file/Countershaft"]', options)


class ProcessTests(unittest.TestCase):
    def test_linux_flatpak_location_is_detected_and_ambiguity_is_reported(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary)
            flatpak = home / ".var/app/org.prismlauncher.PrismLauncher/data/PrismLauncher"
            (flatpak / "instances").mkdir(parents=True)
            with patch.object(prism.sys, "platform", "linux"), patch.object(Path, "home", return_value=home), \
                    patch.dict(os.environ, {"XDG_DATA_HOME": str(home / ".local/share")}):
                self.assertEqual(prism.default_prism_dir(), flatpak)
                (home / ".local/share/PrismLauncher/instances").mkdir(parents=True)
                with self.assertRaisesRegex(PackError, "--prism-dir"):
                    prism.default_prism_dir()

    def test_running_launcher_is_rejected_without_reading_process_arguments(self):
        process = subprocess.CompletedProcess([], 0, "123 /Applications/Prism Launcher.app/Contents/MacOS/prismlauncher\n", "")
        with patch.object(prism.subprocess, "run", return_value=process) as run:
            with self.assertRaisesRegex(PackError, "Close Prism"):
                prism.require_stopped(Path("/some/prism"))
        self.assertEqual(run.call_args.args[0], ["ps", "-axo", "pid=,comm="])


if __name__ == "__main__":
    unittest.main()
