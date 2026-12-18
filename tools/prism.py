"""Install a verified build into Prism, with checksummed downloads and rollback."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
from http.client import IncompleteRead
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
from urllib.error import URLError
from urllib.request import Request, urlopen
import uuid
import zipfile

from packlib import PackError, atomic_write, json_bytes, safe_path, verify_archive


def default_prism_dir():
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/PrismLauncher"
    candidates = [Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "PrismLauncher",
                  Path.home() / ".var/app/org.prismlauncher.PrismLauncher/data/PrismLauncher"]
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
            result = subprocess.run(["lsof", "-a", "-p", pid, "-d", "cwd", "-Fn"],
                                    capture_output=True, text=True)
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
        raise PackError("The local installer supports macOS and Linux. Import the .mrpack in Prism on Windows.")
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


def valid_mod(path, mod):
    if not path.is_file() or path.is_symlink() or path.stat().st_size != mod["size"]:
        return False
    digests = {kind: hashlib.new(kind) for kind in ["sha1", "sha512"]}
    with path.open("rb") as source:
        while chunk := source.read(1024 * 1024):
            for digest in digests.values():
                digest.update(chunk)
    return all(digests[kind].hexdigest() == mod[kind] for kind in digests)


def fetch_mod(mod, cache, reuse):
    destination = cache / f"{mod['sha512']}.jar"
    if valid_mod(destination, mod):
        return destination, "cached"
    for directory in reuse:
        source = directory / mod["filename"]
        if valid_mod(source, mod):
            descriptor, temporary = tempfile.mkstemp(prefix=".reuse-", dir=cache)
            os.close(descriptor)
            try:
                shutil.copyfile(source, temporary)
                if not valid_mod(Path(temporary), mod):
                    raise PackError(f"The source mod changed while copying: {mod['filename']}")
                os.replace(temporary, destination)
            finally:
                Path(temporary).unlink(missing_ok=True)
            return destination, "reused"
    for attempt in range(3):
        descriptor, temporary = tempfile.mkstemp(prefix=".download-", dir=cache)
        try:
            request = Request(mod["download"], headers={"User-Agent": "Countershaft-local-pack-tool"})
            with os.fdopen(descriptor, "wb") as output, urlopen(request, timeout=60) as response:
                if not response.geturl().startswith("https://cdn.modrinth.com/"):
                    raise PackError("A mod download redirected outside the official Modrinth CDN.")
                received = 0
                while chunk := response.read(1024 * 1024):
                    received += len(chunk)
                    if received > mod["size"]:
                        raise PackError(f"Download exceeds its pinned size: {mod['filename']}")
                    output.write(chunk)
            if not valid_mod(Path(temporary), mod):
                raise PackError(f"Checksum or size mismatch: {mod['filename']}")
            os.replace(temporary, destination)
            return destination, "downloaded"
        except (URLError, TimeoutError, ConnectionError, IncompleteRead) as error:
            if attempt == 2:
                raise PackError(f"Cannot download {mod['filename']}: {error}") from error
        finally:
            Path(temporary).unlink(missing_ok=True)
    raise PackError(f"Cannot download {mod['filename']}")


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
        new = {key: value for key, value in new.items()
               if key == "resourcePacks" or key not in old or previous.get(key) != value}
    # Keep all other controls, audio, accessibility, and display preferences.
    old.update(new)
    return "".join(f"{key}:{value}\n" for key, value in old.items())


def preserve_dh_identity(current, preset):
    old = tomllib.loads(current).get("server", {})
    new = tomllib.loads(preset).get("server", {})
    fields = [f"{key} = {json.dumps(old[key])}" for key in ["serverId", "serverKey", "levelKeyPrefix"]
              if key in old and key not in new]
    if not fields:
        return preset
    if "[server]" in preset:
        return preset.replace("[server]", "[server]\n" + "\n".join(fields), 1)
    return preset + "\n[server]\n" + "\n".join(fields) + "\n"


def java_path(prism, explicit, major):
    explicit = explicit.expanduser() if explicit else None
    candidates = [explicit] if explicit else sorted((prism / "java").glob("*/bin/java"))
    for candidate in candidates:
        if not candidate or not candidate.is_file():
            continue
        result = subprocess.run([str(candidate), "-version"], capture_output=True, text=True, timeout=15)
        if result.returncode == 0 and re.search(rf'version "{major}(?:\.|\")', result.stderr + result.stdout):
            return candidate.absolute()
    if explicit:
        raise PackError(f"The supplied executable is not a working Java {major} installation.")
    return None


def instance_config(current, pack, java, instance):
    if not current:
        current = "[General]\nInstanceType=OneSix\n"
    general = re.search(r"(?ms)^\[General\]\s*\n(.*?)(?=^\[|\Z)", current)
    if not general:
        raise PackError("The existing instance.cfg has no [General] section.")
    body = general[1]
    settings = {"InstanceType": "OneSix", "name": instance, "iconKey": pack.meta["slug"],
                "ExportName": pack.meta["name"], "ExportVersion": pack.meta["version"],
                "ExportSummary": pack.meta["summary"], "ManagedPack": "false", "AutomaticJava": "true",
                "OverrideMemory": "true", "MaxMemAlloc": str(pack.meta["memory_mib"]), "MinMemAlloc": "512",
                "notes": f"{pack.meta['name']} {pack.meta['version']}. Update it with ./countershaft install."}
    if java:
        settings.update(OverrideJavaLocation="true", JavaPath=str(java))
    elif "JavaPath=" not in body:
        settings["OverrideJavaLocation"] = "false"
    for key, value in settings.items():
        pattern = rf"(?m)^{re.escape(key)}=.*$"
        if re.search(pattern, body):
            body = re.sub(pattern, lambda match: f"{key}={value}", body)
        else:
            body += f"{key}={value}\n"
    return current[:general.start(1)] + body + current[general.end(1):]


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
    hashes = {path.relative_to(preset).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
              for path in sorted(preset.rglob("*")) if path.is_file()}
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
            raise PackError("Prism's component manifest is invalid. Inspect mmc-pack.json before installing.") from error
        if (old.get("formatVersion") == 1 and len(old["components"]) == len(components)
                and set(existing) == {item["uid"] for item in components}
                and all(existing[item["uid"]].get("version") == item["version"] for item in components)):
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
        if not same_path(prism / relative, stage / relative):
            operations.append({"path": relative, "existed": (prism / relative).exists()})
    if not operations:
        return None, 0
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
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
            target.parent.mkdir(parents=True, exist_ok=True)
            os.replace(stage / relative, target)
        journal.unlink()
    except BaseException:
        recover(prism, slug)
        raise
    return backup, len(operations)


def install(pack, prism, instance=None, reuse_mods=None, java=None, progress=print, reset_config=False):
    prism = prism.expanduser().resolve()
    instance = instance or pack.meta["name"]
    validate_instance_name(instance)
    if not (prism / "instances").is_dir():
        raise PackError(f"No Prism installation found at {prism}. Use --prism-dir to select it.")
    verify_archive(pack, pack.archive)
    require_stopped(prism)
    slug = pack.meta["slug"]
    with install_lock(prism, slug):
        recover(prism, slug)
        target = f"instances/{instance}"
        reject_symlinks(prism, target)
        current = prism / target
        if current.exists() and not (current / ".countershaft.json").is_file():
            raise PackError(f"{instance} is not owned by this installer. Choose a new --instance name.")
        installed = json.loads((current / ".countershaft.json").read_text()) if current.exists() else {}
        if not isinstance(installed, dict):
            raise PackError("The installation marker is not valid. Inspect .countershaft.json before continuing.")
        previous_configs = installed.get("config_hashes", {})
        if not isinstance(previous_configs, dict):
            raise PackError("The installed config inventory is not valid. Inspect .countershaft.json before continuing.")
        if installed.get("option_defaults") is not None and not isinstance(installed["option_defaults"], dict):
            raise PackError("The installed options inventory is not valid. Inspect .countershaft.json before continuing.")
        cache = pack.root / ".cache/mods"
        cache.mkdir(parents=True, exist_ok=True)
        reuse = [current / "minecraft/mods"]
        if reuse_mods:
            reuse.append(reuse_mods.expanduser().resolve())
        with tempfile.TemporaryDirectory(prefix=f".{slug}-stage-", dir=prism) as directory:
            stage = Path(directory)
            game = stage / target / "minecraft"
            game.mkdir(parents=True)
            with zipfile.ZipFile(pack.archive) as archive:
                for name in archive.namelist():
                    if name.startswith("overrides/"):
                        destination = game / safe_path(name).relative_to("overrides")
                        destination.parent.mkdir(parents=True, exist_ok=True)
                        destination.write_bytes(archive.read(name))
            statuses = {"cached": 0, "reused": 0, "downloaded": 0}
            (game / "mods").mkdir()
            with ThreadPoolExecutor(max_workers=4) as pool:
                results = pool.map(lambda mod: fetch_mod(mod, cache, reuse), pack.mods)
                for number, (mod, (source, status)) in enumerate(zip(pack.mods, results), 1):
                    shutil.copyfile(source, game / "mods" / mod["filename"])
                    statuses[status] += 1
                    if number % 16 == 0 or number == len(pack.mods):
                        progress(f"Verified {number}/{len(pack.mods)} mod files.")
            old_game = current / "minecraft"
            config_hashes = prepare_configs(old_game / "config", game / "config", previous_configs, reset_config)
            option_defaults = dict(line.split(":", 1) for line in (game / "options.txt").read_text().splitlines() if ":" in line)
            if (old_game / "options.txt").exists():
                (game / "options.txt").write_text(merge_options(
                    (old_game / "options.txt").read_text(), (game / "options.txt").read_text(),
                    None if reset_config else installed.get("option_defaults")))
            dh = Path("config/DistantHorizons.toml")
            if (old_game / dh).is_file():
                (game / dh).write_text(preserve_dh_identity(
                    (old_game / dh).read_text(), (game / dh).read_text()))
            local_java = java_path(prism, java, pack.meta["java"])
            config = (current / "instance.cfg").read_text() if (current / "instance.cfg").is_file() else ""
            (stage / target / "instance.cfg").write_text(instance_config(config, pack, local_java, instance))
            components = [{"uid": "org.lwjgl3", "version": "3.3.3", "dependencyOnly": True},
                          {"uid": "net.minecraft", "version": pack.meta["minecraft"], "important": True},
                          {"uid": "net.neoforged", "version": pack.meta["neoforge"]}]
            (stage / target / "mmc-pack.json").write_bytes(component_manifest(current / "mmc-pack.json", components))
            with pack.archive.open("rb") as source:
                archive_hash = hashlib.file_digest(source, "sha512").hexdigest()
            marker = {"name": pack.meta["name"], "version": pack.meta["version"],
                      "archive_sha512": archive_hash, "mods": len(pack.mods),
                      "config_hashes": config_hashes, "option_defaults": option_defaults}
            (stage / target / ".countershaft.json").write_bytes(json_bytes(marker))
            icon = stage / "icons" / f"{slug}.png"
            icon.parent.mkdir()
            shutil.copyfile(pack.root / "assets/brand/icon-256.png", icon)
            owned = [f"{target}/{name}" for name in ["instance.cfg", "mmc-pack.json", ".countershaft.json"]]
            owned += [f"{target}/minecraft/{name}" for name in ["mods", "config", "options.txt",
                      f"resourcepacks/{pack.meta['name']}", f"moonlight-global-datapacks/{pack.meta['name']}", pack.meta["name"]]]
            if (game / "defaultconfigs").exists():
                owned.append(f"{target}/minecraft/defaultconfigs")
            owned.append(f"icons/{slug}.png")
            require_stopped(prism)
            backup, changed = apply_transaction(prism, stage, owned, slug, instance)
            result = {"name": marker["name"], "version": marker["version"], "archive_sha512": archive_hash,
                      "mods": len(pack.mods), **statuses, "instance": str(current), "changed_paths": changed,
                      "backup": str(backup) if backup else None}
            atomic_write(pack.root / ".audit/last-install.json", json_bytes(result))
            return result
