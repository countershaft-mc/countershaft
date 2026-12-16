#!/usr/bin/env python3
"""Check an actual installed game, generated LOD data, and saved field-guide state."""

import argparse
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import tomllib

from packlib import PackError, atomic_write, json_bytes, load_pack
from prism import valid_mod
from read_nbt import read_level


def verify(pack, instance, world, saved):
    game = instance / "minecraft"
    world = game / "saves" / world
    if not (instance / ".countershaft.json").is_file() or not (world / ".countershaft-test-world").is_file():
        raise PackError("Choose an installed Countershaft instance and a marked disposable verification world.")
    text = (game / "logs/latest.log").read_text(errors="replace")
    debug = (game / "logs/debug.log").read_text(errors="replace")
    errors = [line for line in text.splitlines() if "/ERROR]" in line or "/FATAL]" in line]
    with pack.archive.open("rb") as source:
        archive_hash = hashlib.file_digest(source, "sha512").hexdigest()
    marker = json.loads((instance / ".countershaft.json").read_text())
    checks = {
        "installed_archive_matches_build": marker["archive_sha512"] == archive_hash,
        "world_entered": "logged in with entity id" in text,
        "dh_renderer_initialized": "Renderer setup complete" in text,
        "single_mod_loading_worker": "Using 1 threads for parallel mod-loading" in debug,
        "no_error_or_fatal_log_entries": not errors,
        "no_renderer_shutdown": "Unexpected Renderer error" not in text and "Renderer disabled to try preventing" not in text,
        "no_c2me_sampler_fallback": "Failed to create cached rough sampler" not in text,
        "all_locked_mods_verified": all(valid_mod(game / "mods" / mod["filename"], mod) for mod in pack.mods),
        "exact_mod_set": {p.name for p in (game / "mods").glob("*.jar")} == {m["filename"] for m in pack.mods},
    }
    dh = tomllib.loads((game / "config/DistantHorizons.toml").read_text())
    checks["dh_mac_render_fix"] = dh["client"]["advanced"]["graphics"]["genericRendering"]["enableGenericRendering"] is False
    database = world / "data/DistantHorizons.sqlite"
    sections = 0
    if database.is_file():
        with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as db:
            sections = db.execute("SELECT COUNT(*) FROM FullData").fetchone()[0]
    checks["distant_terrain_generated"] = sections > 0
    book_info = None
    if saved:
        level = read_level(world / "level.dat")["Data"]
        player = level.get("Player", {})
        books = [item for item in player.get("Inventory", []) if item.get("id") == "minecraft:written_book"
                 and pack.meta["name"] in str(item.get("components", {}))]
        checks["one_field_guide"] = len(books) == 1
        if books:
            book = books[0]["components"]["minecraft:written_book_content"]
            pages = []
            for page in book["pages"]:
                raw = page.get("raw", page) if isinstance(page, dict) else page
                component = json.loads(raw) if isinstance(raw, str) else raw
                pages.append(component if isinstance(component, str) else component["text"])
            checks["guide_pages_match_source"] = pages == json.loads((pack.root / "pack/guide.json").read_text())
            book_info = {"books": len(books), "pages": len(pages)}
        checks["replacement_recipe_unlocked"] = f"{pack.meta['slug']}:field_guide" in player.get("recipeBook", {}).get("recipes", [])
        checks["global_data_pack_enabled"] = f"file/{pack.meta['name']}" in level.get("DataPacks", {}).get("Enabled", [])
    return {"passed": all(checks.values()), "checks": checks, "lod_sections": sections,
            "guide": book_info, "errors": errors, "archive_sha512": archive_hash}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--instance", type=Path, required=True)
    parser.add_argument("--world", default="Countershaft Verification")
    parser.add_argument("--saved", action="store_true", help="Check saved guide and recipe data after closing the game.")
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = verify(load_pack(), args.instance.expanduser().resolve(), args.world, args.saved)
        atomic_write(args.report, json_bytes(report))
        print(json.dumps(report, indent=2))
        return 0 if report["passed"] else 1
    except (PackError, OSError, ValueError, sqlite3.Error) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
