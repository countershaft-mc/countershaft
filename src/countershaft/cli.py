"""Command line for building, testing, installing and releasing the pack."""

import argparse
import json
import os
from pathlib import Path
import shutil
import sys

from . import archive
from .project import PackError, check_version, dev_version, load_project


def _print(result, as_json):
    if as_json or not isinstance(result, dict):
        print(
            json.dumps(result, indent=2) if not isinstance(result, str) else result,
            end="" if isinstance(result, str) else "\n",
        )
        return
    for key, value in result.items():
        if isinstance(value, list):
            print(f"{key}: {len(value)}")
            for item in value:
                print(f"  {item}")
        else:
            print(f"{key}: {value}")


def _progress(message):
    print(message, file=sys.stderr, flush=True)


def cmd_build(project, args):
    version = check_version(args.version) if args.version else project.version if args.release else dev_version(project)
    for old in project.dist.glob(f"{project.slug}-*.mrpack*"):
        old.unlink()
    return archive.build(project, version)


def cmd_check(project, args):
    path = args.archive or _latest_archive(project)
    return archive.check(project, path)


def _latest_archive(project):
    builds = sorted(project.dist.glob(f"{project.slug}-*.mrpack"), key=lambda path: path.stat().st_mtime)
    if not builds:
        raise PackError("No build in dist/. Run `countershaft build` first.")
    return builds[-1]


def cmd_install(project, args):
    from .install import default_prism_dir, install

    built = archive.build(project, dev_version(project))
    return install(
        project,
        project.root / built["archive"],
        args.prism_dir or default_prism_dir(),
        args.instance,
        args.reuse_mods,
        args.java,
        progress=_progress,
        reset_config=args.reset_config,
    )


def cmd_lock(project, args):
    from .lock import update_lock

    return update_lock(project, args.mods)


def _server(project, args, baseline=False, dump=False, commands=(), console=False):
    from . import server
    from .java import find_java

    java = find_java(project.java, [args.java])
    server.install_server(project, java, _progress)
    fresh = getattr(args, "fresh", False)
    server.prepare(project, baseline=baseline, dump=dump, fresh=fresh, progress=_progress)
    return server.run(project, java, commands, timeout=args.timeout, console=console, progress=_progress)


def cmd_server(project, args):
    result = _server(project, args, commands=args.command, console=args.console)
    if not args.console and (not result["started"] or result["errors"]):
        result["failed"] = True
    return result


def cmd_realism(project, args):
    from . import realism, server

    if args.check:
        result = _server(project, args, dump=True)
        produced = server.server_dir(project) / "kubejs/dump.json"
        if not result["started"] or not produced.is_file():
            raise PackError(f"The server didn't write a dump. See {result['log']}")
        found = realism.check_loaded(project.root, produced)
        found["server_errors"] = result["errors"]
        found["failed"] = any(found.values())
        return found
    dump = args.dump
    if not dump:
        result = _server(project, args, baseline=True)
        produced = server.server_dir(project) / "kubejs/dump.json"
        if not result["started"] or not produced.is_file():
            raise PackError(f"The baseline server didn't write a dump. See {result['log']}")
        dump = project.cache / "realism/dump.json"
        dump.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(produced, dump)
    from .mods import fetch_all

    paths, _ = fetch_all(project, project.mods, progress=_progress)
    jars = [server.minecraft_data_jar(project)] + [paths[name] for name in sorted(paths)]
    return realism.write(project.root, dump, jars)


def cmd_release(project, args):
    from . import release

    if args.release_command == "prepare":
        return release.prepare(project, args.version)
    if args.release_command == "notes":
        return release.notes(project, args.version)
    path = args.archive or project.archive()
    return release.modrinth_upload(project, Path(path), os.environ.get("MODRINTH_TOKEN"), dry_run=args.dry_run)


def cmd_version(project, args):
    return dev_version(project) + "\n" if args.dev else project.version + "\n"


def cmd_brand(project, args):
    from .brand import export

    return export(panorama_only=args.panorama)


def parser():
    root = argparse.ArgumentParser(prog="countershaft", description=__doc__)
    root.add_argument("--json", action="store_true", help="Print results as JSON.")
    commands = root.add_subparsers(dest="command", required=True, metavar="COMMAND")

    build = commands.add_parser("build", help="Build the .mrpack into dist/.")
    group = build.add_mutually_exclusive_group()
    group.add_argument("--release", action="store_true", help="Use the plain version from pack.toml.")
    group.add_argument("--version", help="Use this exact version.")
    build.set_defaults(run=cmd_build)

    check = commands.add_parser("check", help="Check that a built archive matches the source.")
    check.add_argument("archive", nargs="?", type=Path, help="Defaults to the newest build in dist/.")
    check.set_defaults(run=cmd_check)

    install = commands.add_parser("install", help="Build and install into a Prism Launcher instance (macOS, Linux).")
    install.add_argument("--prism-dir", type=Path, help="Prism's data folder, if it isn't in the usual place.")
    install.add_argument("--instance", help="Instance name. Defaults to the pack name.")
    install.add_argument("--reuse-mods", type=Path, help="A folder of mod JARs to reuse instead of downloading.")
    install.add_argument("--java", type=Path, help="Java executable for the instance. Defaults to Prism's choice.")
    install.add_argument("--reset-config", action="store_true", help="Replace all settings with the pack's.")
    install.set_defaults(run=cmd_install)

    lock = commands.add_parser("lock", help="Lock the mods in a folder to their Modrinth downloads.")
    lock.add_argument("--mods", type=Path, required=True, help="Mods folder of a test instance.")
    lock.set_defaults(run=cmd_lock)

    for name, help_text in [
        ("server", "Start the pack on a local dedicated server and report errors."),
        ("realism", "Regenerate pack/generated from pack/realism.toml."),
    ]:
        command = commands.add_parser(name, help=help_text)
        command.add_argument("--java", type=Path, help="Java executable. Defaults to JAVA_HOME or PATH.")
        command.add_argument("--timeout", type=int, default=900, help="Seconds before the server is killed.")
        if name == "server":
            command.add_argument("--fresh", action="store_true", help="Generate a new world.")
            command.add_argument("--command", action="append", default=[], help="Server command to run after startup.")
            command.add_argument("--console", action="store_true", help="Keep the server running with its console.")
            command.set_defaults(run=cmd_server)
        else:
            command.add_argument("--dump", type=Path, help="Use an existing dump instead of starting a server.")
            command.add_argument(
                "--check", action="store_true", help="Start the full pack and check that nothing removed is left."
            )
            command.set_defaults(run=cmd_realism)

    release = commands.add_parser("release", help="Prepare a release, print notes, or upload to Modrinth.")
    steps = release.add_subparsers(dest="release_command", required=True)
    prepare = steps.add_parser("prepare", help="Set the version and date the changelog's Unreleased section.")
    prepare.add_argument("version")
    notes = steps.add_parser("notes", help="Print a version's changelog section.")
    notes.add_argument("version", nargs="?")
    modrinth = steps.add_parser("modrinth", help="Upload a release build to Modrinth (needs MODRINTH_TOKEN).")
    modrinth.add_argument("archive", nargs="?", type=Path)
    modrinth.add_argument("--dry-run", action="store_true", help="Show what would be sent.")
    release.set_defaults(run=cmd_release)

    version = commands.add_parser("version", help="Print the pack version.")
    version.add_argument("--dev", action="store_true", help="Print the version a build would get.")
    version.set_defaults(run=cmd_version)

    brand = commands.add_parser("brand", help="Redraw and export the brand images.")
    brand.add_argument("--panorama", action="store_true", help="Only the title-screen panorama.")
    brand.set_defaults(run=cmd_brand)
    return root


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        result = args.run(load_project(), args)
    except (PackError, OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    _print(result, args.json)
    return 1 if isinstance(result, dict) and result.get("failed") else 0
