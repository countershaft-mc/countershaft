"""A small, complete pack project for fast tests. The real pack is only built where a test needs it."""

import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from countershaft.project import load_project

JAR = b"a small pinned mod file for tests\n"
MOD = {
    "filename": "fixture.jar",
    "size": len(JAR),
    "sha1": hashlib.sha1(JAR).hexdigest(),
    "sha512": hashlib.sha512(JAR).hexdigest(),
    "project_id": "fixture",
    "slug": "fixture",
    "title": "Fixture",
    "version_id": "fixture1",
    "version_number": "1.0.0",
    "download": "https://cdn.modrinth.com/fixture.jar",
    "client_side": "required",
    "server_side": "required",
    "license": "MIT",
    "dependencies": [],
}
PACK_TOML = """\
[pack]
name = "Countershaft"
slug = "countershaft"
version = "1.2.0"
summary = "A test pack."

[game]
minecraft = "1.21.1"
neoforge = "21.1.268"
java = 21
memory_mib = 4096

[release]
modrinth_project = "test-project"

[server]
known_errors = ["Harmless/KNOWN"]
"""
BOOK = "pack/resourcepack/assets/patchouli/patchouli_books/countershaft/en_us"
FILES = {
    "pack.toml": PACK_TOML,
    "mods.lock.json": json.dumps({"format": 1, "mods": [MOD]}),
    "CHANGELOG.md": "# Changelog\n\n## [Unreleased]\n\n- Added a thing.\n\n## [1.1.0] - 2026-01-01\n\n- First.\n",
    "pack/options.txt": 'renderDistance:12\nresourcePacks:["vanilla","mod_resources","file/Countershaft"]\n',
    "pack/config/terralith.json": json.dumps({"modules": {"skylands": False, "intro_message": True}}),
    "pack/config/MouseTweaks.cfg": "RMBTweak=1\n",
    "pack/config/fml.toml": "maxThreads = 1\n",
    "pack/kubejs/server_scripts/example.js": "// example\n",
    "pack/datapack/pack.mcmeta": json.dumps({"pack": {"pack_format": 48, "description": "data"}}),
    "pack/datapack/data/countershaft/advancement/milestones/root.json": json.dumps({"criteria": {}}),
    "pack/generated/data/countershaft/tags/item/example.json": json.dumps({"values": []}),
    "pack/generated/trees/countershaft/families/example.json": json.dumps({"primitive_log": "oak_log"}),
    "pack/resourcepack/pack.mcmeta": json.dumps({"pack": {"pack_format": 34, "description": "resources"}}),
    "pack/patchouli_books/countershaft/book.json": json.dumps(
        {"name": "Handbook", "landing_text": "Start at $(l:basics/welcome)Welcome$()."}
    ),
    f"{BOOK}/categories/basics.json": json.dumps(
        {"name": "Basics", "description": "Basics.", "icon": "minecraft:stone"}
    ),
    f"{BOOK}/entries/basics/welcome.json": json.dumps(
        {
            "name": "Welcome",
            "icon": "minecraft:stone",
            "category": "patchouli:basics",
            "pages": [{"type": "patchouli:quest", "trigger": "countershaft:milestones/root", "text": "Hi."}],
        }
    ),
    "licenses/example-LICENSE.txt": "License text.\n",
    "docs/THIRD-PARTY.md": "# Third-party data\n",
    "docs/PLAYER-GUIDE.md": "# Player guide\n",
}
IMAGES = ["icon-256.png", "title.png", "edition.png"] + [f"panorama/panorama_{face}.png" for face in range(6)]


def write_project(root):
    for name, content in FILES.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    for name in IMAGES:
        path = root / "assets/brand" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"\x89PNG fixture")
    return load_project(root)


class ProjectTestCase(unittest.TestCase):
    """Each test gets its own fixture project in a temporary folder."""

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.temporary = Path(temporary.name)
        self.root = self.temporary / "source"
        self.project = write_project(self.root)

    def reload(self):
        self.project = load_project(self.root)
        return self.project
