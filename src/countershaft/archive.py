"""Build the Modrinth .mrpack archive from source and check a built archive against it."""

import hashlib
import json
from pathlib import Path, PurePosixPath
import posixpath
import re
import tomllib
import zipfile

from .project import PackError, atomic_write, json_bytes, safe_path

# Files a pack must never carry: worlds, logs, accounts and other per-player state.
FORBIDDEN = {
    "saves",
    "logs",
    "crash-reports",
    "screenshots",
    "backups",
    "accounts.json",
    "servers.dat",
    "usercache.json",
    "usernamecache.json",
    "sodium-fingerprint.json",
}
# A fixed timestamp keeps archives byte-identical across machines.
TIMESTAMP = (2026, 1, 1, 0, 0, 0)


def make_index(project, version):
    # Server-side gameplay mods also run in singleplayer, so every file is required on the client.
    return {
        "formatVersion": 1,
        "game": "minecraft",
        "versionId": version,
        "name": project.name,
        "summary": project.summary,
        "dependencies": {"minecraft": project.minecraft, "neoforge": project.neoforge},
        "files": [
            {
                "path": "mods/" + mod["filename"],
                "hashes": {"sha1": mod["sha1"], "sha512": mod["sha512"]},
                "env": {"client": "required", "server": mod["server_side"]},
                "downloads": [mod["download"]],
                "fileSize": mod["size"],
            }
            for mod in sorted(project.mods, key=lambda mod: mod["filename"].casefold())
        ],
    }


def credits(project):
    lines = [
        f"# {project.name} mods",
        "",
        "The pack downloads these exact files from Modrinth. Each mod keeps its own license.",
        "",
        "| Mod | Version | License |",
        "| --- | --- | --- |",
    ]
    for mod in sorted(project.mods, key=lambda mod: mod["title"].casefold()):
        lines.append(
            f"| [{mod['title']}](https://modrinth.com/mod/{mod['slug']}/version/"
            f"{mod['version_id']}) | {mod['version_number']} | {mod['license']} |"
        )
    return ("\n".join(lines) + "\n").encode()


def add_tree(files, source, destination, merge=False):
    for path in sorted(source.rglob("*")):
        if path.is_symlink():
            raise PackError(f"Symlinks can't be packed: {path}")
        if path.is_file() and path.name != ".DS_Store":
            name = f"{destination}/{path.relative_to(source).as_posix()}"
            if merge and name in files:
                raise PackError(f"Generated data collides with hand-written data: {name}")
            files[name] = path.read_bytes()


def add_generated(files, root, data):
    """The realism generator's output: a datapack, and Dynamic Trees tree packs for the game folder."""
    generated = root / "pack/generated"
    add_tree(files, generated / "data", f"{data}/data", merge=True)
    add_tree(files, generated / "trees", "overrides/trees")


def make_payload(project, version=None):
    """Every archive entry, as a name-to-bytes mapping."""
    root, name = project.root, project.name
    data = f"overrides/moonlight-global-datapacks/{name}"
    resource = f"overrides/resourcepacks/{name}"
    files = {"modrinth.index.json": json_bytes(make_index(project, version or project.version))}
    add_tree(files, root / "pack/config", "overrides/config")
    add_tree(files, root / "pack/kubejs", "overrides/kubejs")
    add_tree(files, root / "pack/datapack", data)
    add_generated(files, root, data)
    add_tree(files, root / "licenses", f"{data}/licenses")
    add_tree(files, root / "pack/resourcepack", resource)
    brand = root / "assets/brand"
    icon = (brand / "icon-256.png").read_bytes()
    files.update({"icon.png": icon, f"{resource}/pack.png": icon, f"{data}/pack.png": icon})
    title = f"{resource}/assets/minecraft/textures/gui/title"
    for texture in ["minecraft", "minceraft"]:
        files[f"{title}/{texture}.png"] = (brand / "title.png").read_bytes()
    files[f"{title}/edition.png"] = (brand / "edition.png").read_bytes()
    for face in range(6):
        files[f"{title}/background/panorama_{face}.png"] = (brand / f"panorama/panorama_{face}.png").read_bytes()
    files["overrides/options.txt"] = (root / "pack/options.txt").read_bytes()
    files[f"{data}/THIRD-PARTY.md"] = (root / "docs/THIRD-PARTY.md").read_bytes()
    files[f"overrides/{name}/PLAYER-GUIDE.md"] = (root / "docs/PLAYER-GUIDE.md").read_bytes()
    files[f"overrides/{name}/MODS.md"] = credits(project)
    check_handbook(files, project.slug, data, resource)
    validate_payload(files)
    return files


# The MDX tags GuideME 21.1 understands. A misspelled tag would show as an error on the page.
GUIDE_TAGS = {
    "BlockImage", "Color", "Column", "CommandLink", "ItemGrid", "ItemIcon", "ItemImage", "ItemLink",
    "KeyBind", "Recipe", "RecipeFor", "RecipesFor", "Row", "SubPages",
}  # fmt: skip


def guide_front_matter(text, path):
    """Read the small YAML subset the handbook uses: top-level keys, one level of keys, and lists."""
    if not text.startswith("---\n") or "\n---\n" not in text[3:]:
        raise PackError(f"Handbook page {path} needs front matter between --- lines.")
    header, body = text[4:].split("\n---\n", 1)
    data, key = {}, None
    for line in header.splitlines():
        if not line.strip():
            continue
        if not line.startswith(" "):
            key, _, value = (part.strip() for part in line.partition(":"))
            data[key] = value or None
        elif key is None:
            raise PackError(f"Handbook page {path} has front matter that can't be read.")
        elif line.strip().startswith("- "):
            data[key] = data[key] if isinstance(data[key], list) else []
            data[key].append(line.strip()[2:].strip())
        else:
            name, _, value = (part.strip() for part in line.partition(":"))
            data[key] = data[key] if isinstance(data[key], dict) else {}
            data[key][name] = value
    return data, body


def check_handbook(files, namespace, data, resource):
    """Reject a handbook whose pages, links, tags or milestones don't resolve, or milestones with rewards."""
    definition = f"{resource}/assets/{namespace}/guideme_guides/handbook.json"
    if definition not in files:
        raise PackError(f"The handbook needs pack/resourcepack/assets/{namespace}/guideme_guides/handbook.json.")
    json.loads(files[definition])
    folder = f"{resource}/assets/{namespace}/guides/{namespace}/handbook/"
    pages = {name[len(folder) :]: files[name].decode() for name in files if name.startswith(folder)}
    if "index.md" not in pages or "roadmap.md" not in pages:
        raise PackError("The handbook needs an index.md and a roadmap.md page.")
    owners = {}
    for path, text in pages.items():
        if not path.endswith(".md") or path != path.lower():
            raise PackError(f"Handbook pages must be lowercase .md files: {path}")
        front, body = guide_front_matter(text, path)
        navigation = front.get("navigation")
        if not isinstance(navigation, dict) or not navigation.get("title"):
            raise PackError(f"Handbook page {path} needs a navigation title.")
        if navigation.get("parent") and navigation["parent"] not in pages:
            raise PackError(f"Handbook page {path} has a missing parent: {navigation['parent']}")
        if not body.lstrip().startswith("# "):
            raise PackError(f"Handbook page {path} must start with a # heading.")
        for item in front.get("item_ids") or []:
            if item in owners:
                raise PackError(f"Handbook pages {owners[item]} and {path} both claim {item}.")
            owners[item] = path
        for tag in re.findall(r"<([A-Z][A-Za-z]*)", body):
            if tag not in GUIDE_TAGS:
                raise PackError(f"Handbook page {path} uses an unknown tag: <{tag}>")
        for target in re.findall(r"\]\(([^)\s]+)\)", body):
            if re.match(r"https?://", target):
                continue
            linked = posixpath.normpath(str(PurePosixPath(path).parent / target.split("#")[0]))
            if linked not in pages:
                raise PackError(f"Handbook page {path} links to a missing page: {target}")
    advancements = {}
    for name in files:
        match = re.fullmatch(rf"{re.escape(data)}/data/([^/]+)/advancement/(.+)\.json", name)
        if match:
            advancements[f"{match[1]}:{match[2]}"] = json.loads(files[name])
    for identifier, advancement in advancements.items():
        if not identifier.startswith(f"{namespace}:milestones/"):
            continue
        if advancement.get("rewards"):
            raise PackError(f"Milestones must not give rewards: {identifier}")
        if advancement.get("parent") and advancement["parent"] not in advancements:
            raise PackError(f"Milestone {identifier} has a missing parent.")
        title = advancement.get("display", {}).get("title")
        if advancement.get("parent") and f"| {title} |" not in pages["roadmap.md"]:
            raise PackError(f"The handbook roadmap doesn't list the milestone {identifier}.")


def validate_payload(files):
    names = set()
    for name, content in files.items():
        path = safe_path(name)
        if name.casefold() in names:
            raise PackError(f"Two archive entries differ only by case: {name}")
        names.add(name.casefold())
        if set(path.parts) & FORBIDDEN or path.suffix in {".jar", ".bak", ".sqlite", ".disabled"}:
            raise PackError(f"Personal, runtime or mod file in the pack: {name}")
        if path.suffix in {".png", ".ogg", ".nbt"}:
            continue
        text = content.decode("utf-8")
        if re.search(r"/Users/|/home/|[A-Za-z]:\\{1,2}Users|accessToken|clientToken", text):
            raise PackError(f"Machine-specific path or account data in {name}")
        try:
            if path.suffix == ".toml":
                tomllib.loads(text)
            elif path.suffix in {".json", ".mcmeta"} and not re.search(r"^\s*(//|/\*)", text, re.MULTILINE):
                # Some mods read JSON with comments; those files can only be checked by the mod itself.
                json.loads(text)
        except ValueError as error:
            raise PackError(f"{name} doesn't parse: {error}") from error


def write_archive(path, files):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    try:
        # Stored entries avoid zlib differences between platforms; the mods dominate download size anyway.
        with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_STORED) as archive:
            for name, content in sorted(files.items()):
                info = zipfile.ZipInfo(name, date_time=TIMESTAMP)
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                archive.writestr(info, content)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def sha512(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha512").hexdigest()


def build(project, version=None):
    version = version or project.version
    path = project.archive(version)
    files = make_payload(project, version)
    write_archive(path, files)
    digest = sha512(path)
    atomic_write(path.with_name(path.name + ".sha512"), f"{digest}  {path.name}\n".encode())
    return {
        "archive": str(path.relative_to(project.root)),
        "version": version,
        "mods": len(project.mods),
        "entries": len(files),
        "bytes": path.stat().st_size,
        "sha512": digest,
    }


def check(project, path=None):
    """Confirm an archive holds exactly what the current source builds, for the version it declares."""
    path = Path(path) if path else project.archive()
    try:
        with zipfile.ZipFile(path) as archive:
            if archive.testzip() is not None:
                raise PackError(f"{path.name} has a corrupt entry.")
            version = json.loads(archive.read("modrinth.index.json"))["versionId"]
            expected = make_payload(project, version)
            names = archive.namelist()
            if len(names) != len(set(names)) or set(names) != set(expected):
                raise PackError(f"{path.name} has different files than the source builds. Rebuild it.")
            for name, content in expected.items():
                if archive.read(name) != content:
                    raise PackError(f"{path.name} differs from source at {name}. Rebuild it.")
    except (zipfile.BadZipFile, KeyError) as error:
        raise PackError(f"{path} is not a valid .mrpack. Rebuild it.") from error
    return {"archive": str(path), "version": version, "entries": len(expected), "sha512": sha512(path)}
