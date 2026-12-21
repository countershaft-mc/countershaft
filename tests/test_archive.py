import json
import os
import zipfile

from countershaft.archive import build, check, make_payload
from countershaft.project import PackError, load_project

from .support import BOOK, ProjectTestCase

DATA = "overrides/moonlight-global-datapacks/Countershaft"
RESOURCES = "overrides/resourcepacks/Countershaft"


class BuildTests(ProjectTestCase):
    def test_build_is_reproducible_and_lists_pinned_mods(self):
        first = build(self.project)
        archive = self.project.archive()
        content = archive.read_bytes()
        for path in self.root.rglob("*"):
            os.utime(path, (1000000000, 1000000000))
        self.assertEqual(build(self.project), first)
        self.assertEqual(archive.read_bytes(), content)
        self.assertEqual(archive.with_name(archive.name + ".sha512").read_text().split()[0], first["sha512"])
        with zipfile.ZipFile(archive) as output:
            index = json.loads(output.read("modrinth.index.json"))
            names = output.namelist()
        self.assertEqual(index["versionId"], "1.2.0")
        self.assertEqual(index["dependencies"], {"minecraft": "1.21.1", "neoforge": "21.1.268"})
        [mod] = index["files"]
        self.assertEqual(mod["path"], "mods/fixture.jar")
        self.assertEqual(mod["downloads"], ["https://cdn.modrinth.com/fixture.jar"])
        for name in [
            "overrides/options.txt",
            f"{DATA}/pack.png",
            f"{DATA}/licenses/example-LICENSE.txt",
            f"{DATA}/data/countershaft/tags/item/example.json",
            f"{RESOURCES}/pack.mcmeta",
            f"{RESOURCES}/assets/minecraft/textures/gui/title/background/panorama_5.png",
            "overrides/Countershaft/MODS.md",
        ]:
            self.assertIn(name, names)

    def test_dev_builds_carry_their_version(self):
        result = build(self.project, "1.2.0+dev.abc1234")
        self.assertTrue(result["archive"].endswith("countershaft-1.2.0+dev.abc1234.mrpack"))
        self.assertEqual(check(self.project, self.root / result["archive"])["version"], "1.2.0+dev.abc1234")

    def test_changed_source_fails_check_until_rebuilt(self):
        build(self.project)
        with (self.root / "pack/options.txt").open("a") as output:
            output.write("fov:80\n")
        with self.assertRaisesRegex(PackError, "differs from source"):
            check(self.project)
        build(self.project)
        check(self.project)
        (self.root / "pack/config/new.toml").write_text("a = 1\n")
        with self.assertRaisesRegex(PackError, "different files"):
            check(self.project)

    def test_broken_handbook_fails_the_build(self):
        page = self.root / BOOK / "broken.md"
        header = "---\nnavigation:\n  title: Broken\n---\n\n"
        cases = [
            (header + "# Broken\n\nSee [nowhere](nowhere.md).\n", "missing page"),
            (header + '# Broken\n\n<ItemLnk id="minecraft:stone" />\n', "unknown tag"),
            (header + "No heading.\n", "# heading"),
            ("# Broken\n", "front matter"),
            ("---\nnavigation:\n  parent: index.md\n---\n\n# Broken\n", "navigation title"),
            ("---\nnavigation:\n  title: Broken\n  parent: gone.md\n---\n\n# Broken\n", "missing parent"),
            ("---\nnavigation:\n  title: Broken\nitem_ids:\n  - minecraft:stone\n---\n\n# Broken\n", "both claim"),
        ]
        for content, message in cases:
            page.write_text(content)
            with self.subTest(message=message), self.assertRaisesRegex(PackError, message):
                make_payload(self.project)
        page.unlink()
        make_payload(self.project)

    def test_every_milestone_is_on_the_roadmap(self):
        milestone = self.root / "pack/datapack/data/countershaft/advancement/milestones/second.json"
        milestone.write_text(json.dumps({"parent": "countershaft:milestones/root", "display": {"title": "Second"}}))
        with self.assertRaisesRegex(PackError, "roadmap doesn't list"):
            make_payload(self.project)

    def test_milestones_cannot_give_rewards(self):
        milestone = self.root / "pack/datapack/data/countershaft/advancement/milestones/paid.json"
        milestone.write_text(json.dumps({"parent": "countershaft:milestones/root", "rewards": {"experience": 5}}))
        with self.assertRaisesRegex(PackError, "rewards"):
            make_payload(self.project)
        milestone.write_text(json.dumps({"parent": "countershaft:milestones/missing"}))
        with self.assertRaisesRegex(PackError, "missing parent"):
            make_payload(self.project)

    def test_unsafe_or_personal_inputs_are_rejected(self):
        config = self.root / "pack/config"
        cases = [
            ("local.toml", 'java = "/Users/somebody/bin/java"\n', "Machine-specific"),
            ("windows.toml", 'java = "C:\\\\Users\\\\somebody\\\\java.exe"\n', "Machine-specific"),
            ("broken.json", "{not json", "doesn't parse"),
            ("broken.toml", "a = ", "doesn't parse"),
            ("extra.jar", "jar", "mod file"),
        ]
        for name, content, message in cases:
            (config / name).write_text(content)
            with self.subTest(name=name), self.assertRaisesRegex(PackError, message):
                make_payload(self.project)
            (config / name).unlink()
        (config / "linked.toml").symlink_to(self.root / "pack.toml")
        with self.assertRaisesRegex(PackError, "Symlinks"):
            make_payload(self.project)

    def test_generated_data_cannot_overwrite_hand_written_data(self):
        clash = self.root / "pack/generated/data/countershaft/advancement/milestones/root.json"
        clash.parent.mkdir(parents=True)
        clash.write_text("{}")
        with self.assertRaisesRegex(PackError, "collides"):
            make_payload(self.project)


class RealPackTests(ProjectTestCase):
    def test_the_real_pack_builds_and_keeps_its_handbook(self):
        files = make_payload(load_project())
        prefix = f"{DATA}/data/countershaft/"
        guide = 'guideme:guide[guideme:guide_id="countershaft:handbook"]'
        self.assertIn(guide, files[prefix + "function/give_handbook.mcfunction"].decode())
        recipe = json.loads(files[prefix + "recipe/handbook.json"])
        self.assertEqual(recipe["result"]["components"], {"guideme:guide_id": "countershaft:handbook"})
        self.assertIn(f"{RESOURCES}/assets/countershaft/guideme_guides/handbook.json", files)
        self.assertFalse(any("patchouli" in name for name in files))
        self.assertGreater(sum("/advancement/milestones/" in name for name in files), 5)
        options = files["overrides/options.txt"].decode()
        self.assertIn('"mod_resources","file/Countershaft"]', options)
        self.assertFalse(any(name.endswith(".jar") for name in files))
