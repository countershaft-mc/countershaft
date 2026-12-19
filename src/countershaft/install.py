"""Install a build into Prism Launcher with verified mods, preserved player settings and rollback."""

from contextlib import contextmanager
from datetime import UTC, datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import uuid
import zipfile

from .archive import check, sha512
from .mods import fetch_all
from .project import PackError, atomic_write, json_bytes, safe_path


def default_prism_dir():
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/PrismLauncher"
    candidates = [
        Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "PrismLauncher",
        Path.home() / ".var/app/org.prismlauncher.PrismLauncher/data/PrismLauncher",
    ]
    installed = [path for path in candidates if (path / "instances").is_dir()]
    if len(installed) > 1:
        raise PackError("Both standard and Flatpak Prism installations exist. Select one with --prism-dir.")
    return installed[0] if installed else candidates[0]


def validate_instance_name(name):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._-]*", name) or name.endswith((" ", ".")):
        raise PackError("Use a simple instance folder name without slashes or trailing dots.")


def reject_symlinks(root, relative):
    current = root
    for part in safe_path(relative).parts:
        current /= part
        if current.is_symlink():
            raise PackError(f"Refusing to replace a symlink: {current}")
    if current.is_dir() and any(path.is_symlink() for path in current.rglob("*")):
        raise PackError(f"A managed directory contains symlinks: {current}")


def require_stopped(prism):
    result = subprocess.run(["ps", "-axo", "pid=,comm="], capture_output=True, text=True, check=True)
    for line in result.stdout.splitlines():
        fields = line.strip().split(None, 1)
        if len(fields) != 2:
            continue
        pid, command = fields
        executable = Path(command).name.casefold()
        if executable in {"prismlauncher", "prismlauncher.exe"}:
            raise PackError("Close Prism Launcher before installing, then run the command again.")
        if executable not in {"java", "java.exe"}:
            continue
        if sys.platform == "darwin":
            result = subprocess.run(["lsof", "-a", "-p", pid, "-d", "cwd", "-Fn"], capture_output=True, text=True)
            directories = [Path(line[1:]) for line in result.stdout.splitlines() if line.startswith("n")]
        else:
            try:
                directories = [Path(f"/proc/{pid}/cwd").resolve(strict=True)]
            except OSError:
                directories = []
        if any(directory.is_relative_to(prism / "instances") for directory in directories):
            raise PackError("Close the Minecraft games running from this Prism installation first.")


@contextmanager
def install_lock(prism, slug):
    if sys.platform == "win32":
        raise PackError("The installer runs on macOS and Linux. On Windows, import the .mrpack in Prism instead.")
    import fcntl

    with (prism / f".{slug}-install.lock").open("a+") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise PackError("Another pack installation is running. Let it finish first.") from error
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def merge_options(current, defaults, previous=None):
    old = dict(line.split(":", 1) for line in current.splitlines() if ":" in line)
    new = dict(line.split(":", 1) for line in defaults.splitlines() if ":" in line)
    try:
        packs = json.loads(old.get("resourcePacks", "[]"))
        wanted = json.loads(new["resourcePacks"])
        if not isinstance(packs, list) or any(not isinstance(pack, str) for pack in packs):
            raise ValueError("resourcePacks must be an array of names")
    except (ValueError, TypeError) as error:
        raise PackError(f"Cannot read the existing resource-pack selection: {error}") from error
    # The pack's own resource pack goes last so it overrides mod resources such as Create's models and names.
    own = [name for name in wanted if name.startswith("file/")]
    order = [name for name in packs if name not in own] + [name for name in wanted if name not in own] + own
    new["resourcePacks"] = json.dumps(list(dict.fromkeys(order)), separators=(",", ":"))
    if previous is not None:
        new = {
            key: value
            for key, value in new.items()
            if key == "resourcePacks" or key not in old or previous.get(key) != value
        }
    # Keep all other controls, audio, accessibility, and display preferences.
    old.update(new)
    return "".join(f"{key}:{value}\n" for key, value in old.items())


def preserve_dh_identity(current, preset):
    old = tomllib.loads(current).get("server", {})
    new = tomllib.loads(preset).get("server", {})
    fields = [
        f"{key} = {json.dumps(old[key])}"
        for key in ["serverId", "serverKey", "levelKeyPrefix"]
        if key in old and key not in new
    ]
    if not fields:
        return preset
    if "[server]" in preset:
        return preset.replace("[server]", "[server]\n" + "\n".join(fields), 1)
    return preset + "\n[server]\n" + "\n".join(fields) + "\n"


def prism_java(prism, explicit, major):
    """A Java for the instance: the one given, or one of Prism's own runtimes. None lets Prism choose."""
    from .java import find_java

    candidates = [explicit] if explicit else sorted((prism / "java").glob("*/bin/java"))
    return find_java(major, candidates, required=bool(explicit), search_system=False)


def instance_config(current, project, java, instance, version):
    if not current:
        current = "[General]\nInstanceType=OneSix\n"
    general = re.search(r"(?ms)^\[General\]\s*\n(.*?)(?=^\[|\Z)", current)
    if not general:
        raise PackError("The existing instance.cfg has no [General] section.")
    body = general[1]
    settings = {
        "InstanceType": "OneSix",
        "name": instance,
        "iconKey": project.slug,
        "ExportName": project.name,
        "ExportVersion": version,
        "ExportSummary": project.summary,
        "ManagedPack": "false",
        "AutomaticJava": "true",
        "OverrideMemory": "true",
        "MaxMemAlloc": str(project.memory_mib),
        "MinMemAlloc": "512",
        "notes": f"{project.name} {version}",
    }
    if java:
        settings.update(OverrideJavaLocation="true", JavaPath=str(java))
    elif "JavaPath=" not in body:
        settings["OverrideJavaLocation"] = "false"
    for key, value in settings.items():
        pattern = rf"(?m)^{re.escape(key)}=.*$"
        if re.search(pattern, body):
            line = f"{key}={value}"
            body = re.sub(pattern, lambda match, line=line: line, body)
        else:
            body += f"{key}={value}\n"
    return current[: general.start(1)] + body + current[general.end(1) :]


def same_path(left, right):
    if not left.exists():
        return False
    if left.is_file() and right.is_file():
        return left.read_bytes() == right.read_bytes()
    if left.is_dir() and right.is_dir():
        a = {p.relative_to(left): p for p in left.rglob("*") if p.is_file()}
        b = {p.relative_to(right): p for p in right.rglob("*") if p.is_file()}
        return a.keys() == b.keys() and all(a[key].read_bytes() == b[key].read_bytes() for key in a)
    return False


def prepare_configs(current, preset, previous, reset):
    hashes = {
        path.relative_to(preset).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(preset.rglob("*"))
        if path.is_file()
    }
    if current.is_dir() and not reset:
        removed = previous.keys() - hashes.keys()
        for path in current.rglob("*"):
            if not path.is_file():
                continue
            relative = path.relative_to(current).as_posix()
            if relative in removed:
                continue
            if relative not in hashes or previous.get(relative) == hashes[relative]:
                destination = preset / relative
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, destination)
    return hashes


def component_manifest(current, components):
    if current.is_file():
        try:
            old = json.loads(current.read_text())
            existing = {item["uid"]: item for item in old["components"]}
        except (KeyError, TypeError, ValueError) as error:
            raise PackError(
                "Prism's component manifest is invalid. Inspect mmc-pack.json before installing."
            ) from error
        if (
            old.get("formatVersion") == 1
            and len(old["components"]) == len(components)
            and set(existing) == {item["uid"] for item in components}
            and all(existing[item["uid"]].get("version") == item["version"] for item in components)
        ):
            return current.read_bytes()
    return json_bytes({"formatVersion": 1, "components": components})


def remove(path):
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink(missing_ok=True)


def recover(prism, slug):
    journal = prism / f".{slug}-install-pending.json"
    if not journal.exists():
        return False
    state = json.loads(journal.read_text())
    backup = safe_path(state["backup"])
    instance = state["instance"]
    validate_instance_name(instance)
    if backup.parts[:2] != ("backups", slug) or len(backup.parts) != 3:
        raise PackError("An unrecognized installation journal needs manual inspection.")
    for operation in reversed(state["operations"]):
        relative = safe_path(operation["path"])
        if relative.parts[:2] != ("instances", instance) and str(relative) != f"icons/{slug}.png":
            raise PackError("The recovery journal contains an unexpected target.")
        reject_symlinks(prism, str(relative))
        target, original = prism / relative, prism / backup / relative
        if original.exists():
            remove(target)
            target.parent.mkdir(parents=True, exist_ok=True)
            os.replace(original, target)
        elif not operation["existed"]:
            remove(target)
    journal.unlink()
    return True


def apply_transaction(prism, stage, paths, slug, instance):
    operations = []
    for relative in paths:
        reject_symlinks(prism, relative)
        current, staged = prism / relative, stage / relative
        if (current.exists() or staged.exists()) and not same_path(current, staged):
            operations.append({"path": relative, "existed": current.exists()})
    if not operations:
        return None, 0
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
    backup = prism / "backups" / slug / stamp
    journal = prism / f".{slug}-install-pending.json"
    state = {"instance": instance, "backup": backup.relative_to(prism).as_posix(), "operations": operations}
    backup.mkdir(parents=True)
    atomic_write(backup / "transaction.json", json_bytes(state))
    atomic_write(journal, json_bytes(state))
    try:
        for operation in operations:
            relative = operation["path"]
            target, original = prism / relative, backup / relative
            if operation["existed"]:
                original.parent.mkdir(parents=True, exist_ok=True)
                os.replace(target, original)
            # A folder the pack no longer ships is only moved to the backup.
            if (stage / relative).exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                os.replace(stage / relative, target)
        journal.unlink()
    except BaseException:
        recover(prism, slug)
        raise
    return backup, len(operations)


def install(project, archive, prism, instance=None, reuse_mods=None, java=None, progress=print, reset_config=False):
    prism = Path(prism).expanduser().resolve()
    instance = instance or project.name
    validate_instance_name(instance)
    if not (prism / "instances").is_dir():
        raise PackError(f"No Prism installation at {prism}. Pass its data folder with --prism-dir.")
    version = check(project, archive)["version"]
    require_stopped(prism)
    slug = project.slug
    with install_lock(prism, slug):
        recover(prism, slug)
        target = f"instances/{instance}"
        reject_symlinks(prism, target)
        current = prism / target
        marker_path = current / ".countershaft.json"
        if current.exists() and not marker_path.is_file():
            raise PackError(
                f"The {instance} instance wasn't made by this installer. Pick another name with --instance."
            )
        installed = json.loads(marker_path.read_text()) if current.exists() else {}
        if (
            not isinstance(installed, dict)
            or not isinstance(installed.get("config_hashes", {}), dict)
            or not isinstance(installed.get("option_defaults") or {}, dict)
        ):
            raise PackError(f"{marker_path} is damaged. Fix or delete it, then install again.")
        mods, statuses = fetch_all(project, project.mods, [current / "minecraft/mods", reuse_mods], progress)
        with tempfile.TemporaryDirectory(prefix=f".{slug}-stage-", dir=prism) as directory:
            stage = Path(directory)
            game = stage / target / "minecraft"
            game.mkdir(parents=True)
            with zipfile.ZipFile(archive) as source:
                for name in source.namelist():
                    if name.startswith("overrides/"):
                        destination = game / safe_path(name).relative_to("overrides")
                        destination.parent.mkdir(parents=True, exist_ok=True)
                        destination.write_bytes(source.read(name))
            (game / "mods").mkdir()
            for filename, path in mods.items():
                shutil.copyfile(path, game / "mods" / filename)
            old_game = current / "minecraft"
            config_hashes = prepare_configs(
                old_game / "config", game / "config", installed.get("config_hashes", {}), reset_config
            )
            options = (game / "options.txt").read_text()
            option_defaults = dict(line.split(":", 1) for line in options.splitlines() if ":" in line)
            if (old_game / "options.txt").exists():
                (game / "options.txt").write_text(
                    merge_options(
                        (old_game / "options.txt").read_text(),
                        options,
                        None if reset_config else installed.get("option_defaults"),
                    )
                )
            dh = Path("config/DistantHorizons.toml")
            if (old_game / dh).is_file():
                (game / dh).write_text(preserve_dh_identity((old_game / dh).read_text(), (game / dh).read_text()))
            local_java = prism_java(prism, java, project.java)
            config = (current / "instance.cfg").read_text() if (current / "instance.cfg").is_file() else ""
            (stage / target / "instance.cfg").write_text(
                instance_config(config, project, local_java, instance, version)
            )
            components = [
                {"uid": "org.lwjgl3", "version": "3.3.3", "dependencyOnly": True},
                {"uid": "net.minecraft", "version": project.minecraft, "important": True},
                {"uid": "net.neoforged", "version": project.neoforge},
            ]
            (stage / target / "mmc-pack.json").write_bytes(component_manifest(current / "mmc-pack.json", components))
            marker = {
                "name": project.name,
                "version": version,
                "archive_sha512": sha512(Path(archive)),
                "mods": len(project.mods),
                "config_hashes": config_hashes,
                "option_defaults": option_defaults,
            }
            (stage / target / ".countershaft.json").write_bytes(json_bytes(marker))
            icon = stage / "icons" / f"{slug}.png"
            icon.parent.mkdir()
            shutil.copyfile(project.root / "assets/brand/icon-256.png", icon)
            owned = [f"{target}/{name}" for name in ["instance.cfg", "mmc-pack.json", ".countershaft.json"]]
            owned += [
                f"{target}/minecraft/{name}"
                for name in [
                    "mods",
                    "config",
                    "kubejs",
                    "patchouli_books",
                    "trees",
                    "options.txt",
                    project.name,
                    f"resourcepacks/{project.name}",
                    f"moonlight-global-datapacks/{project.name}",
                ]
            ]
            owned.append(f"icons/{slug}.png")
            require_stopped(prism)
            backup, changed = apply_transaction(prism, stage, owned, slug, instance)
            return {
                "instance": str(current),
                "version": version,
                "mods": len(project.mods),
                **statuses,
                "changed_paths": changed,
                "backup": str(backup) if backup else None,
            }
