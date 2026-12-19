"""Resolve a folder of mod JARs to exact Modrinth downloads and write mods.lock.json."""

import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .mods import USER_AGENT, file_hashes
from .project import PackError, atomic_write, json_bytes, load_project


def api(path, payload=None):
    request = Request(
        "https://api.modrinth.com/v2/" + path,
        data=json.dumps(payload).encode() if payload is not None else None,
        headers={"User-Agent": USER_AGENT, "Content-Type": "application/json"},
    )
    try:
        with urlopen(request, timeout=60) as response:
            return json.load(response)
    except (HTTPError, URLError, TimeoutError) as error:
        raise PackError(f"Can't reach the Modrinth API: {error}") from error


def resolve(project, directory):
    directory = directory.expanduser().resolve()
    jars = sorted(directory.glob("*.jar"))
    if not jars:
        raise PackError(f"No enabled JARs found in {directory}")
    local = []
    for jar in jars:
        if jar.is_symlink() or not jar.is_file():
            raise PackError(f"Use regular mod files when creating a lock: {jar.name}")
        local.append({"filename": jar.name, "size": jar.stat().st_size, **file_hashes(jar)})
    found = api("version_files", {"hashes": [mod["sha512"] for mod in local], "algorithm": "sha512"})
    missing = [mod["filename"] for mod in local if mod["sha512"] not in found]
    if missing:
        raise PackError("No official Modrinth file matches: " + ", ".join(missing))
    ids = sorted({version["project_id"] for version in found.values()})
    projects = {}
    for offset in range(0, len(ids), 100):
        for info in api("projects?" + urlencode({"ids": json.dumps(ids[offset : offset + 100])})):
            projects[info["id"]] = info
    mods = []
    for mod in local:
        version = found[mod["sha512"]]
        info = projects[version["project_id"]]
        if project.minecraft not in version["game_versions"] or "neoforge" not in version["loaders"]:
            raise PackError(f"Modrinth doesn't list {mod['filename']} for NeoForge on Minecraft {project.minecraft}.")
        official = next(file for file in version["files"] if file["hashes"].get("sha512") == mod["sha512"])
        if official["size"] != mod["size"] or official["hashes"].get("sha1") != mod["sha1"]:
            raise PackError(f"Official download metadata differs from the local file: {mod['filename']}")
        sides = {
            side: info[side] if info[side] in {"required", "optional", "unsupported"} else "optional"
            for side in ["client_side", "server_side"]
        }
        mods.append(
            {
                **mod,
                "project_id": info["id"],
                "slug": info["slug"],
                "title": info["title"],
                "version_id": version["id"],
                "version_number": version["version_number"],
                "download": official["url"],
                **sides,
                "license": info["license"]["id"],
                "dependencies": sorted(
                    version["dependencies"], key=lambda dependency: json.dumps(dependency, sort_keys=True)
                ),
            }
        )
    lock = {"format": 1, "mods": mods}
    load_project(project.root, lock=lock)
    return lock


def update_lock(project, directory):
    lock = resolve(project, directory)
    old = {mod["slug"]: mod["version_number"] for mod in project.mods}
    new = {mod["slug"]: mod["version_number"] for mod in lock["mods"]}
    atomic_write(project.root / "mods.lock.json", json_bytes(lock))
    return {
        "mods": len(lock["mods"]),
        "added": sorted(new.keys() - old.keys()),
        "removed": sorted(old.keys() - new.keys()),
        "updated": sorted(slug for slug in new.keys() & old.keys() if new[slug] != old[slug]),
    }
