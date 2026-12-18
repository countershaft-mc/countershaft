#!/usr/bin/env python3
"""Build Countershaft or install its current source into Prism Launcher."""

import argparse
import json
from pathlib import Path
import sys

from packlib import PackError, build, load_pack, verify_archive


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("build", help="Build and validate the .mrpack offline.")
    commands.add_parser("check", help="Check the built archive against the current source.")
    lock = commands.add_parser("lock", help="Resolve an installed mod set to pinned official downloads.")
    lock.add_argument("--mods", type=Path, required=True, help="The test instance's enabled-mod directory.")
    realism = commands.add_parser("realism", help="Regenerate pack/generated from pack/realism.toml.")
    realism.add_argument("--dump", type=Path, required=True, help="Runtime dump written by the maintainer KubeJS script.")
    realism.add_argument("--mods", type=Path, required=True, help="Directory with the locked mod JARs.")
    realism.add_argument("--minecraft-data", type=Path, required=True, help="Minecraft's data JAR (the server '-extra' JAR).")
    setup = commands.add_parser("install", help="Build, download pinned mods, and install in Prism.")
    setup.add_argument("--prism-dir", type=Path, help="Prism data directory; defaults to this user's normal installation.")
    setup.add_argument("--instance", help="Prism instance folder to create or update (default: pack name).")
    setup.add_argument("--reuse-mods", type=Path, help="Verify and reuse JARs in this directory before downloading.")
    setup.add_argument("--java", type=Path, help="Use this Java executable locally; never included in the archive.")
    setup.add_argument("--reset-config", action="store_true", help="Restore all mod settings and listed game options to the pack preset.")
    args = parser.parse_args()
    try:
        pack = load_pack()
        if args.command == "lock":
            from lock_mods import update_lock
            report = update_lock(pack, args.mods)
        elif args.command == "realism":
            from realism import write
            locked = {mod["filename"] for mod in pack.mods}
            jars = [args.minecraft_data] + sorted(p for p in args.mods.glob("*.jar") if p.name in locked)
            report = write(pack.root, args.dump, jars)
        elif args.command == "check":
            report = verify_archive(pack, pack.archive)
        else:
            report = build(pack)
            if args.command == "install":
                from prism import default_prism_dir, install
                report = install(pack, args.prism_dir or default_prism_dir(), args.instance,
                                 args.reuse_mods, args.java, reset_config=args.reset_config)
        print(json.dumps(report, indent=2))
        if args.command == "build":
            print(f"Built dist/{pack.filename}")
        return 0
    except (PackError, OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
