from unittest.mock import patch

from countershaft import server

from .support import ProjectTestCase


class ServerTests(ProjectTestCase):
    def test_log_errors_ignore_known_problems(self):
        logs = server.server_dir(self.project) / "logs"
        logs.mkdir(parents=True)
        (logs / "latest.log").write_text(
            "[12:00:00] [main/INFO] [x/]: fine\n"
            "[12:00:01] [main/ERROR] [x/Harmless/KNOWN]: expected\n"
            "[12:00:02] [Server thread/ERROR] [y/]: real problem\n"
            "[12:00:03] [main/FATAL] [z/]: worse\n"
        )
        errors = server.log_errors(self.project, logs.parent)
        self.assertEqual([line.split("]: ")[1] for line in errors], ["real problem", "worse"])

    def test_console_patterns(self):
        self.assertTrue(server.READY.search("[12:00:00] [Server thread/INFO] [minecraft/]: Done (19.7s)! For help"))
        self.assertTrue(server.CRASHED.search("Crash report saved to: crash.txt"))
        self.assertFalse(server.CRASHED.search("[main/INFO]: Loading 96 mods"))

    def test_prepare_copies_server_files_and_baseline_leaves_out_generated_data(self):
        cache = self.project.cache / "mods"
        cache.mkdir(parents=True)
        mod = self.project.mods[0]
        (cache / f"{mod['sha512']}.jar").write_bytes(b"")
        with patch.object(server, "fetch_all", return_value=({"fixture.jar": cache / f"{mod['sha512']}.jar"}, {})):
            directory = server.prepare(self.project, progress=lambda message: None)
            data = directory / "moonlight-global-datapacks/Countershaft"
            self.assertTrue((directory / "mods/fixture.jar").exists())
            self.assertTrue((data / "data/countershaft/tags/item/example.json").is_file())
            self.assertTrue((directory / "trees/countershaft/families/example.json").is_file())
            self.assertFalse((directory / "options.txt").exists())
            self.assertFalse((directory / "resourcepacks").exists())
            self.assertIn("-Xmx4096M", (directory / "user_jvm_args.txt").read_text())
            server.prepare(self.project, baseline=True, progress=lambda message: None)
            self.assertFalse((data / "data/countershaft/tags/item/example.json").exists())
            self.assertFalse((directory / "trees/countershaft/families/example.json").exists())
            self.assertTrue((directory / "kubejs/server_scripts/zz_realism_dump.js").is_file())
