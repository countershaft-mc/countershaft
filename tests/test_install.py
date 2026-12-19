from http.client import IncompleteRead
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch
import zipfile

from countershaft import install as installer
from countershaft import mods
from countershaft.archive import build
from countershaft.project import PackError, json_bytes

from .support import JAR, ProjectTestCase


def response(content):
    reply = io.BytesIO(content)
    reply.geturl = lambda: "https://cdn.modrinth.com/fixture.jar"
    return reply


class InstallTestCase(ProjectTestCase):
    def setUp(self):
        super().setUp()
        self.prism = self.temporary / "prism"
        (self.prism / "instances").mkdir(parents=True)
        self.reuse = self.temporary / "reusable-mods"
        self.reuse.mkdir()
        (self.reuse / "fixture.jar").write_bytes(JAR)
        self.rebuild()

    def rebuild(self):
        self.archive = self.root / build(self.project)["archive"]

    def install(self, reset=False):
        with patch.object(installer, "require_stopped"):
            return installer.install(
                self.project,
                self.archive,
                self.prism,
                reuse_mods=self.reuse,
                progress=lambda message: None,
                reset_config=reset,
            )


class InstallTests(InstallTestCase):
    def test_install_keeps_player_files_and_settings_and_then_changes_nothing(self):
        first = self.install()
        instance = Path(first["instance"])
        game = instance / "minecraft"
        self.assertIn("Countershaft 1.2.0", (instance / "instance.cfg").read_text())
        (game / "saves/My workshop").mkdir(parents=True)
        (game / "saves/My workshop/level.dat").write_bytes(b"personal world data")
        (game / "mods/extra.jar").write_bytes(b"an unpinned extra mod")
        (game / "config/local-change.toml").write_text("local_change = true\n")
        terrain = game / "config/terralith.json"
        local_terrain = json.loads(terrain.read_text())
        local_terrain["modules"]["skylands"] = True
        terrain.write_bytes(json_bytes(local_terrain))
        options = game / "options.txt"
        options.write_text(options.read_text().replace("renderDistance:12", "renderDistance:20") + "fov:0.4\n")
        second = self.install()
        self.assertEqual((game / "saves/My workshop/level.dat").read_bytes(), b"personal world data")
        self.assertEqual([path.name for path in (game / "mods").iterdir()], ["fixture.jar"])
        self.assertIn("fov:0.4", options.read_text())
        self.assertIn("renderDistance:20", options.read_text())
        self.assertTrue(json.loads(terrain.read_text())["modules"]["skylands"])
        self.assertTrue((game / "config/local-change.toml").is_file())
        backup = Path(second["backup"]) / "instances/Countershaft/minecraft"
        self.assertEqual((backup / "mods/extra.jar").read_bytes(), b"an unpinned extra mod")
        third = self.install()
        self.assertEqual(third["changed_paths"], 0)
        self.assertIsNone(third["backup"])

    def test_changed_presets_apply_once_and_reset_restores_all_settings(self):
        game = Path(self.install()["instance"]) / "minecraft"
        local = game / "config/my-mod-preferences.json"
        local.write_text('{"preference": true}\n')
        options = game / "options.txt"
        options.write_text(options.read_text().replace("renderDistance:12", "renderDistance:20"))
        source = self.root / "pack/config/terralith.json"
        changed = json.loads(source.read_text())
        changed["modules"]["intro_message"] = False
        source.write_bytes(json_bytes(changed))
        (self.root / "pack/config/MouseTweaks.cfg").unlink()
        self.rebuild()
        updated = self.install()
        self.assertEqual(json.loads((game / "config/terralith.json").read_text()), changed)
        self.assertTrue(local.is_file())
        self.assertFalse((game / "config/MouseTweaks.cfg").exists())
        self.assertIn("renderDistance:20", options.read_text())
        self.assertTrue((Path(updated["backup"]) / "instances/Countershaft/minecraft/config/MouseTweaks.cfg").is_file())
        reset = self.install(reset=True)
        self.assertFalse(local.exists())
        self.assertIn("renderDistance:12", options.read_text())
        self.assertTrue(
            (Path(reset["backup"]) / "instances/Countershaft/minecraft/config/my-mod-preferences.json").is_file()
        )
        self.assertEqual(self.install()["changed_paths"], 0)

    def test_every_archive_file_reaches_the_instance(self):
        game = Path(self.install()["instance"]) / "minecraft"
        with zipfile.ZipFile(self.archive) as archive:
            overrides = [name for name in archive.namelist() if name.startswith("overrides/")]
            for name in overrides:
                self.assertEqual((game / name.removeprefix("overrides/")).read_bytes(), archive.read(name), name)
        self.assertTrue((self.prism / "icons/countershaft.png").is_file())

    def test_folder_the_pack_stops_shipping_moves_to_the_backup(self):
        game = Path(self.install()["instance"]) / "minecraft"
        self.assertTrue((game / "trees/countershaft/families/example.json").is_file())
        shutil.rmtree(self.root / "pack/generated/trees")
        self.rebuild()
        result = self.install()
        self.assertFalse((game / "trees").exists())
        self.assertTrue((Path(result["backup"]) / "instances/Countershaft/minecraft/trees").is_dir())
        self.assertEqual(self.install()["changed_paths"], 0)

    def test_unknown_instance_and_symlink_targets_are_rejected(self):
        target = self.prism / "instances/Countershaft"
        target.mkdir()
        (target / "personal.txt").write_text("leave me here")
        with self.assertRaisesRegex(PackError, "wasn't made by this installer"):
            self.install()
        self.assertEqual((target / "personal.txt").read_text(), "leave me here")
        shutil.rmtree(target)
        outside = self.temporary / "outside"
        outside.mkdir()
        target.symlink_to(outside, target_is_directory=True)
        with self.assertRaisesRegex(PackError, "symlink"):
            self.install()
        self.assertEqual(list(outside.iterdir()), [])

    def test_stale_archive_is_refused(self):
        (self.root / "pack/config/fml.toml").write_text("maxThreads = 2\n")
        with self.assertRaisesRegex(PackError, "Rebuild"):
            self.install()

    def test_failed_swap_rolls_back_all_changed_paths(self):
        self.install()
        target = self.prism / "instances/Countershaft"
        before = {path.relative_to(target): path.read_bytes() for path in target.rglob("*") if path.is_file()}
        (self.root / "pack/config/fml.toml").write_text("maxThreads = 2\n")
        self.rebuild()
        replace = os.replace
        failed = False

        def interrupt(source, destination):
            nonlocal failed
            if not failed and "-stage-" in str(source) and str(destination).endswith("minecraft/config"):
                failed = True
                raise OSError("simulated failure after some files were moved")
            return replace(source, destination)

        with (
            patch.object(installer.os, "replace", side_effect=interrupt),
            self.assertRaisesRegex(OSError, "simulated failure"),
        ):
            self.install()
        self.assertTrue(failed)
        after = {path.relative_to(target): path.read_bytes() for path in target.rglob("*") if path.is_file()}
        self.assertEqual(before, after)
        self.assertFalse((self.prism / ".countershaft-install-pending.json").exists())

    def test_download_mismatch_never_changes_an_installed_instance(self):
        installed = self.install()
        marker = Path(installed["instance"]) / ".countershaft.json"
        before = marker.read_bytes()
        (self.project.cache / "mods" / (self.project.mods[0]["sha512"] + ".jar")).unlink()
        (self.reuse / "fixture.jar").write_bytes(b"corrupt reuse candidate")
        (Path(installed["instance"]) / "minecraft/mods/fixture.jar").write_bytes(b"corrupt current candidate")
        with (
            patch.object(mods, "urlopen", return_value=response(b"bad CDN data")),
            self.assertRaisesRegex(PackError, "locked checksum"),
        ):
            self.install()
        self.assertEqual(marker.read_bytes(), before)
        self.assertFalse((self.prism / ".countershaft-install-pending.json").exists())

    def test_pending_crashed_transaction_is_restored(self):
        self.install()
        relative = "instances/Countershaft/minecraft/options.txt"
        target = self.prism / relative
        original = target.read_bytes()
        saved = self.prism / "backups/countershaft/crashed" / relative
        saved.parent.mkdir(parents=True)
        os.replace(target, saved)
        target.write_text("incomplete installation\n")
        journal = {
            "instance": "Countershaft",
            "backup": "backups/countershaft/crashed",
            "operations": [{"path": relative, "existed": True}],
        }
        (self.prism / ".countershaft-install-pending.json").write_bytes(json_bytes(journal))
        self.assertTrue(installer.recover(self.prism, "countershaft"))
        self.assertEqual(target.read_bytes(), original)
        self.assertFalse(installer.recover(self.prism, "countershaft"))


class DownloadTests(ProjectTestCase):
    def test_truncated_download_retries_and_verifies_the_replacement(self):
        cache = self.project.cache / "mods"
        cache.mkdir(parents=True)
        broken = response(b"")
        broken.read = Mock(side_effect=IncompleteRead(b"partial", 20))
        with patch.object(mods, "urlopen", side_effect=[broken, response(JAR)]) as request:
            path, status = mods.fetch(self.project.mods[0], cache)
        self.assertEqual(request.call_count, 2)
        self.assertEqual(status, "downloaded")
        self.assertTrue(mods.valid_mod(path, self.project.mods[0]))
        self.assertEqual(mods.fetch(self.project.mods[0], cache)[1], "cached")

    def test_downloads_must_stay_on_the_modrinth_cdn(self):
        cache = self.project.cache / "mods"
        cache.mkdir(parents=True)
        moved = response(JAR)
        moved.geturl = lambda: "https://example.com/fixture.jar"
        with patch.object(mods, "urlopen", return_value=moved), self.assertRaisesRegex(PackError, "redirected"):
            mods.fetch(self.project.mods[0], cache)


class SettingsTests(unittest.TestCase):
    def test_dh_identity_and_resource_pack_order_survive_preset_reapplication(self):
        preset = "[client]\nenabled = true\n[server]\nenabled = false\n"
        old = preset + 'serverId = "local-id"\nserverKey = "local-key"\n'
        merged = installer.preserve_dh_identity(old, preset)
        self.assertIn('serverId = "local-id"', merged)
        self.assertEqual(merged, installer.preserve_dh_identity(merged, preset))
        options = installer.merge_options(
            'fov:0.2\nresourcePacks:["vanilla","file/Countershaft","file/UserPack","mod_resources"]\n',
            'fov:0.5\nresourcePacks:["vanilla","mod_resources","file/Countershaft"]\n',
        )
        self.assertIn('resourcePacks:["vanilla","file/UserPack","mod_resources","file/Countershaft"]', options)

    def test_linux_flatpak_location_is_detected_and_ambiguity_is_reported(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary)
            flatpak = home / ".var/app/org.prismlauncher.PrismLauncher/data/PrismLauncher"
            (flatpak / "instances").mkdir(parents=True)
            with (
                patch.object(installer.sys, "platform", "linux"),
                patch.object(Path, "home", return_value=home),
                patch.dict(os.environ, {"XDG_DATA_HOME": str(home / ".local/share")}),
            ):
                self.assertEqual(installer.default_prism_dir(), flatpak)
                (home / ".local/share/PrismLauncher/instances").mkdir(parents=True)
                with self.assertRaisesRegex(PackError, "--prism-dir"):
                    installer.default_prism_dir()

    def test_running_launcher_is_rejected_without_reading_process_arguments(self):
        process = subprocess.CompletedProcess(
            [], 0, "123 /Applications/Prism Launcher.app/Contents/MacOS/prismlauncher\n", ""
        )
        with (
            patch.object(installer.subprocess, "run", return_value=process) as run,
            self.assertRaisesRegex(PackError, "Close Prism"),
        ):
            installer.require_stopped(Path("/some/prism"))
        self.assertEqual(run.call_args.args[0], ["ps", "-axo", "pid=,comm="])
