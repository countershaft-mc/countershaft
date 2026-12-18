"""Portable pack inputs, validation, and deterministic Modrinth archives."""

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import tempfile
import tomllib
from urllib.parse import urlparse
import zipfile


ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN = {"saves", "logs", "crash-reports", "screenshots", "backups", "accounts.json",
             "servers.dat", "usercache.json", "usernamecache.json", "sodium-fingerprint.json"}


class PackError(Exception):
    """An actionable error at a file, network, or launcher boundary."""


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()


def safe_path(value):
    path = PurePosixPath(value)
    if (not value or path.is_absolute() or "\\" in value or ":" in value
            or any(part in {"", ".", ".."} for part in value.split("/"))):
        raise PackError(f"Unsafe pack path: {value!r}")
    return path


def atomic_write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as output:
            output.write(content)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


@dataclass(frozen=True)
class Pack:
    root: Path
    meta: dict
    mods: tuple

    @property
    def filename(self):
        return f"{self.meta['slug']}-{self.meta['version']}.mrpack"

    @property
    def archive(self):
        return self.root / "dist" / self.filename


def load_pack(root=ROOT, mod_lock=None):
    try:
        meta = tomllib.loads((root / "pack.toml").read_text())
        lock = mod_lock if mod_lock is not None else json.loads((root / "mods.lock.json").read_text())
        required = {"name", "slug", "version", "summary", "minecraft", "neoforge", "java",
                    "memory_mib", "data_pack_format", "resource_pack_format", "publishing"}
        if set(meta) != required or lock.get("format") != 1:
            raise PackError("pack.toml or mods.lock.json has an unsupported schema.")
        if not re.fullmatch(r"[a-z][a-z0-9_-]*", meta["slug"]):
            raise PackError("The pack slug must be a Minecraft namespace and a directory name.")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._-]*", meta["name"]):
            raise PackError("The pack name must also be a safe launcher directory name.")
        if not re.fullmatch(r"\d+\.\d+\.\d+(?:-[a-zA-Z0-9.-]+)?", meta["version"]):
            raise PackError("Use a semantic pack version, for example 0.1.0.")
        for key in ["java", "memory_mib", "data_pack_format", "resource_pack_format"]:
            if type(meta[key]) is not int or meta[key] <= 0:
                raise PackError(f"Invalid pack setting: {key}")
        publishing = meta["publishing"]
        if (type(publishing["enabled"]) is not bool
                or publishing["channel"] not in {"alpha", "beta", "release"}
                or not isinstance(publishing["modrinth_project"], str)):
            raise PackError("Invalid publishing settings in pack.toml.")
        mods = tuple(lock["mods"])
        if not mods:
            raise PackError("The mod lock is empty.")
        seen, projects, versions = set(), set(), set()
        for mod in mods:
            name = safe_path(mod["filename"])
            if len(name.parts) != 1 or name.suffix != ".jar" or name.name.casefold() in seen:
                raise PackError(f"Invalid or duplicate mod filename: {name}")
            seen.add(name.name.casefold())
            if mod["project_id"] in projects:
                raise PackError(f"Two versions of the same mod are locked: {mod['title']}")
            projects.add(mod["project_id"])
            versions.add(mod["version_id"])
            for kind, length in [("sha1", 40), ("sha512", 128)]:
                if not re.fullmatch(rf"[0-9a-f]{{{length}}}", mod[kind]):
                    raise PackError(f"Invalid {kind} for {name}")
            if type(mod["size"]) is not int or mod["size"] <= 0:
                raise PackError(f"Invalid download size for {name}")
            url = urlparse(mod["download"])
            if (url.scheme != "https" or url.hostname != "cdn.modrinth.com"
                    or url.username or url.password or url.port not in {None, 443}):
                raise PackError(f"Use an official Modrinth CDN download for {name}")
            for side in ["client_side", "server_side"]:
                if mod[side] not in {"required", "optional", "unsupported"}:
                    raise PackError(f"Invalid {side} metadata for {name}")
        for mod in mods:
            for dependency in mod["dependencies"]:
                if dependency["dependency_type"] != "required":
                    continue
                version, project = dependency.get("version_id"), dependency.get("project_id")
                if ((version and version not in versions) or (project and project not in projects)
                        or (not version and not project)):
                    raise PackError(f"Missing locked dependency for {mod['title']}: {dependency}")
        return Pack(root, meta, mods)
    except (OSError, KeyError, TypeError, ValueError) as error:
        raise PackError(f"Cannot load pack inputs: {error}") from error


def make_index(pack):
    # Server-side gameplay mods also run in the singleplayer client's integrated server.
    return {
        "formatVersion": 1, "game": "minecraft", "versionId": pack.meta["version"],
        "name": pack.meta["name"], "summary": pack.meta["summary"],
        "dependencies": {"minecraft": pack.meta["minecraft"], "neoforge": pack.meta["neoforge"]},
        "files": [{"path": "mods/" + mod["filename"],
                   "hashes": {"sha1": mod["sha1"], "sha512": mod["sha512"]},
                   "env": {"client": "required", "server": mod["server_side"]},
                   "downloads": [mod["download"]], "fileSize": mod["size"]}
                  for mod in sorted(pack.mods, key=lambda mod: mod["filename"].casefold())],
    }


def credits(pack):
    lines = [f"# {pack.meta['name']} mod credits", "", "Each mod retains its original license. "
             "The archive references these exact upstream downloads; it contains no mod JARs.", "",
             "| Mod | Version | License |", "| --- | --- | --- |"]
    for mod in sorted(pack.mods, key=lambda mod: mod["title"].casefold()):
        lines.append(f"| [{mod['title']}](https://modrinth.com/mod/{mod['slug']}/version/"
                     f"{mod['version_id']}) | {mod['version_number']} | {mod['license']} |")
    return ("\n".join(lines) + "\n").encode()


def add_tree(files, source, destination, merge=False):
    for path in sorted(source.rglob("*")):
        if path.is_symlink():
            raise PackError(f"Symlinks cannot be packed: {path.relative_to(source)}")
        if path.is_file():
            name = f"{destination}/{path.relative_to(source).as_posix()}"
            if merge and name in files:
                raise PackError(f"Generated data collides with hand-written data: {name}")
            files[name] = path.read_bytes()


def make_payload(pack):
    meta = pack.meta
    name, namespace = meta["name"], meta["slug"]
    data = f"overrides/moonlight-global-datapacks/{name}"
    resource = f"overrides/resourcepacks/{name}"
    files = {"modrinth.index.json": json_bytes(make_index(pack))}
    add_tree(files, pack.root / "pack/config", "overrides/config")
    add_tree(files, pack.root / "pack/defaultconfigs", "overrides/defaultconfigs")
    add_tree(files, pack.root / "pack/kubejs", "overrides/kubejs")
    add_tree(files, pack.root / "pack/datapack", data)
    add_tree(files, pack.root / "pack/generated", data, merge=True)
    add_tree(files, pack.root / "licenses", f"{data}/licenses")
    add_tree(files, pack.root / "pack/resourcepack", resource)
    icon = (pack.root / "assets/brand/icon-256.png").read_bytes()
    files.update({"icon.png": icon, f"{resource}/pack.png": icon, f"{data}/pack.png": icon})
    for title in ["minecraft", "minceraft"]:
        files[f"{resource}/assets/minecraft/textures/gui/title/{title}.png"] = (pack.root / "assets/brand/title.png").read_bytes()
    files[f"{resource}/assets/minecraft/textures/gui/title/edition.png"] = (pack.root / "assets/brand/edition.png").read_bytes()
    for face in range(6):
        files[f"{resource}/assets/minecraft/textures/gui/title/background/panorama_{face}.png"] = (
            pack.root / f"assets/brand/panorama/panorama_{face}.png").read_bytes()
    files[f"{resource}/pack.mcmeta"] = json_bytes({"pack": {
        "pack_format": meta["resource_pack_format"], "description": f"{name} · Make it run."}})
    files[f"{resource}/assets/minecraft/texts/splashes.txt"] = (
        "Make it run.\nOne more production line.\nHold W to Ponder.\n"
        "Leave room for the railway.\nStart with one useful machine.\n"
        "From the quarry to the kitchen.\nMind the stress capacity!\n").encode()
    files[f"{data}/pack.mcmeta"] = json_bytes({"pack": {
        "pack_format": meta["data_pack_format"], "description": f"{name} handbook milestones and compatibility data"}})
    prefix = f"{data}/data/{namespace}"
    add_tree(files, pack.root / "pack/patchouli_books", "overrides/patchouli_books")
    book = {"patchouli:book": f"patchouli:{namespace}"}
    files[f"{prefix}/advancement/welcome.json"] = json_bytes({
        "criteria": {"join": {"trigger": "minecraft:tick"}},
        "rewards": {"function": f"{namespace}:welcome", "recipes": [f"{namespace}:handbook"]}})
    files[f"{prefix}/function/welcome.mcfunction"] = (
        f"give @s patchouli:guide_book[patchouli:book=\"patchouli:{namespace}\"]\n").encode()
    files[f"{prefix}/recipe/handbook.json"] = json_bytes({
        "type": "minecraft:crafting_shapeless", "ingredients": [{"item": "minecraft:book"}, {"item": "minecraft:andesite"}],
        "result": {"id": "patchouli:guide_book", "count": 1, "components": book}})
    files[f"{prefix}/tags/block/catwalks.json"] = json_bytes({"values": [
        {"id": "copycats:copycat_catwalk", "required": False},
        {"id": "create_connected:copycat_catwalk", "required": False}]})
    files["overrides/options.txt"] = (pack.root / "pack/options.txt").read_bytes()
    files[f"{data}/THIRD-PARTY.md"] = (pack.root / "docs/THIRD-PARTY.md").read_bytes()
    for document in ["PLAYER-GUIDE.md", "PACK-NOTES.md"]:
        files[f"overrides/{name}/{document}"] = (pack.root / "docs" / document).read_bytes()
    files[f"overrides/{name}/MODS.md"] = credits(pack)
    check_handbook(files, namespace, data, resource)
    validate_payload(files)
    return files


def check_handbook(files, namespace, data, resource):
    """Reject a handbook whose categories, links, or milestone triggers do not resolve."""
    content = f"{resource}/assets/patchouli/patchouli_books/{namespace}/en_us/"
    if f"overrides/patchouli_books/{namespace}/book.json" not in files:
        raise PackError("The handbook needs pack/patchouli_books/<slug>/book.json.")
    advancements = {name.removeprefix(f"{data}/data/").replace("/advancement/", ":", 1).removesuffix(".json")
                    for name in files if name.startswith(f"{data}/data/") and "/advancement/" in name}
    categories = {"patchouli:" + name[len(content + "categories/"):-5] for name in files
                  if name.startswith(content + "categories/")}
    entries = {name[len(content + "entries/"):-5]: json.loads(files[name]) for name in files
               if name.startswith(content + "entries/")}
    if not entries:
        raise PackError("The handbook has no entries.")
    book = json.loads(files[f"overrides/patchouli_books/{namespace}/book.json"])
    texts = [("book.json", book.get("landing_text", ""))]
    for path, entry in entries.items():
        if entry.get("category") not in categories:
            raise PackError(f"Handbook entry {path} names a missing category.")
        if not entry.get("pages"):
            raise PackError(f"Handbook entry {path} has no pages.")
        for page in entry["pages"]:
            texts.append((path, page.get("text", "")))
            if page.get("trigger") and page["trigger"] not in advancements:
                raise PackError(f"Handbook entry {path} tracks a missing milestone: {page['trigger']}")
    for path, text in texts:
        for link in re.findall(r"\$\(l:([^)#]+)", text):
            if link not in entries:
                raise PackError(f"Handbook text in {path} links to a missing entry: {link}")
    for name in advancements:
        advancement = json.loads(files[f"{data}/data/{name.replace(':', '/advancement/', 1)}.json"])
        if advancement.get("rewards") and name.startswith(f"{namespace}:milestones/"):
            raise PackError(f"Milestones must not give rewards: {name}")
        if advancement.get("parent") and advancement["parent"] not in advancements and advancement["parent"].startswith(namespace):
            raise PackError(f"Milestone {name} has a missing parent.")


def validate_payload(files):
    names = set()
    for name, content in files.items():
        path = safe_path(name)
        if name.casefold() in names:
            raise PackError(f"Duplicate archive path: {name}")
        names.add(name.casefold())
        if set(path.parts) & FORBIDDEN or path.suffix in {".jar", ".bak", ".sqlite", ".disabled"}:
            raise PackError(f"Personal, runtime, or binary mod file in pack: {name}")
        if path.suffix in {".png"}:
            continue
        text = content.decode("utf-8")
        if any(value in text for value in ["/Users/", "/home/", "accessToken", "clientToken"]):
            raise PackError(f"Machine-specific or account data in {name}")
        if path.suffix == ".toml":
            tomllib.loads(text)
        if path.suffix in {".json", ".mcmeta"} and "//" not in text:
            json.loads(text)


def verify_archive(pack, path):
    expected = make_payload(pack)
    try:
        with zipfile.ZipFile(path) as archive:
            if archive.testzip() is not None or len(archive.namelist()) != len(set(archive.namelist())):
                raise PackError("The archive has a corrupt or duplicate entry.")
            if set(archive.namelist()) != set(expected):
                raise PackError("The archive file list differs from the current source.")
            for name, content in expected.items():
                if archive.read(name) != content:
                    raise PackError(f"The archive differs from source: {name}")
    except zipfile.BadZipFile as error:
        raise PackError("The archive is not a valid ZIP file. Rebuild it from source.") from error
    with path.open("rb") as source:
        digest = hashlib.file_digest(source, "sha512").hexdigest()
    return {"name": pack.meta["name"], "version": pack.meta["version"], "mods": len(pack.mods),
            "entries": len(expected), "bytes": path.stat().st_size,
            "sha512": digest}


def build(pack):
    files = make_payload(pack)
    pack.archive.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".build-", suffix=".mrpack", dir=pack.archive.parent)
    os.close(descriptor)
    temporary = Path(temporary)
    try:
        # Stored entries avoid zlib-version differences across operating systems.
        with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_STORED) as archive:
            for name, content in sorted(files.items()):
                info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_STORED
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                archive.writestr(info, content)
        report = verify_archive(pack, temporary)
        os.replace(temporary, pack.archive)
    finally:
        temporary.unlink(missing_ok=True)
    atomic_write(pack.archive.with_suffix(".mrpack.sha512"),
                 f"{report['sha512']}  {pack.filename}\n".encode())
    atomic_write(pack.archive.parent / "build-report.json", json_bytes(report))
    atomic_write(pack.archive.parent / "MODS.md", credits(pack))
    return report
