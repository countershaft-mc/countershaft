"""Resolve local JARs to exact official Modrinth downloads before changing the lock."""

import hashlib
import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from packlib import PackError, atomic_write, json_bytes, load_pack


def api(path, payload=None):
    request = Request("https://api.modrinth.com/v2/" + path,
                      data=json.dumps(payload).encode() if payload is not None else None,
                      headers={"User-Agent": "Countershaft-local-pack-tool", "Content-Type": "application/json"})
    try:
        with urlopen(request, timeout=60) as response:
            return json.load(response)
    except (HTTPError, URLError, TimeoutError) as error:
        raise PackError(f"Cannot resolve the mod set through Modrinth: {error}") from error


def resolve(pack, directory):
    directory = directory.expanduser().resolve()
    jars = sorted(directory.glob("*.jar"))
    if not jars:
        raise PackError(f"No enabled JARs found in {directory}")
    local = []
    for jar in jars:
        if jar.is_symlink() or not jar.is_file():
            raise PackError(f"Use regular mod files when creating a lock: {jar.name}")
        digests = {kind: hashlib.new(kind) for kind in ["sha1", "sha512"]}
        with jar.open("rb") as source:
            while chunk := source.read(1024 * 1024):
                for digest in digests.values():
                    digest.update(chunk)
        local.append({"filename": jar.name, "size": jar.stat().st_size,
                      **{kind: digest.hexdigest() for kind, digest in digests.items()}})
    found = api("version_files", {"hashes": [mod["sha512"] for mod in local], "algorithm": "sha512"})
    missing = [mod["filename"] for mod in local if mod["sha512"] not in found]
    if missing:
        raise PackError("No official Modrinth file matches: " + ", ".join(missing))
    ids = sorted({version["project_id"] for version in found.values()})
    projects = {}
    for offset in range(0, len(ids), 100):
        for project in api("projects?" + urlencode({"ids": json.dumps(ids[offset:offset + 100])})):
            projects[project["id"]] = project
    mods = []
    for mod in local:
        version = found[mod["sha512"]]
        project = projects[version["project_id"]]
        if pack.meta["minecraft"] not in version["game_versions"] or "neoforge" not in version["loaders"]:
            raise PackError(f"Modrinth does not declare this file compatible with the selected Minecraft/NeoForge: {mod['filename']}")
        official = next(file for file in version["files"] if file["hashes"].get("sha512") == mod["sha512"])
        if official["size"] != mod["size"] or official["hashes"].get("sha1") != mod["sha1"]:
            raise PackError(f"Official download metadata differs from the local file: {mod['filename']}")
        sides = {side: project[side] if project[side] in {"required", "optional", "unsupported"} else "optional"
                 for side in ["client_side", "server_side"]}
        mods.append({**mod, "project_id": project["id"], "slug": project["slug"], "title": project["title"],
                     "version_id": version["id"], "version_number": version["version_number"],
                     "download": official["url"], **sides, "license": project["license"]["id"],
                     "dependencies": sorted(version["dependencies"], key=lambda dependency: json.dumps(dependency, sort_keys=True))})
    lock = {"format": 1, "mods": mods}
    load_pack(pack.root, mod_lock=lock)
    return lock


def update_lock(pack, directory):
    lock = resolve(pack, directory)
    atomic_write(pack.root / "mods.lock.json", json_bytes(lock))
    return {"locked_mods": len(lock["mods"]), "lock": "mods.lock.json"}
