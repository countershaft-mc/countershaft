"""Load and validate the pack definition (pack.toml) and the mod lock (mods.lock.json)."""

from dataclasses import dataclass
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import tempfile
import tomllib
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[2]
# Semantic versioning 2.0.0, with optional pre-release and build metadata.
VERSION = re.compile(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(-[0-9A-Za-z.-]+)?(\+[0-9A-Za-z.-]+)?")


class PackError(Exception):
    """A problem the user can fix: bad input, a failed download, or an unsafe target."""


@dataclass(frozen=True)
class Project:
    root: Path
    name: str
    slug: str
    version: str
    summary: str
    minecraft: str
    neoforge: str
    java: int
    memory_mib: int
    modrinth_project: str
    known_server_errors: tuple
    mods: tuple

    @property
    def dist(self):
        return self.root / "dist"

    @property
    def cache(self):
        return self.root / ".cache"

    def archive(self, version=None):
        return self.dist / f"{self.slug}-{version or self.version}.mrpack"

    @property
    def server_mods(self):
        return tuple(mod for mod in self.mods if mod["server_side"] != "unsupported")


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()


def safe_path(value):
    path = PurePosixPath(value)
    if (
        not value
        or path.is_absolute()
        or "\\" in value
        or ":" in value
        or any(part in {"", ".", ".."} for part in value.split("/"))
    ):
        raise PackError(f"Unsafe path: {value!r}")
    return path


def atomic_write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as output:
            output.write(content)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def check_version(version):
    if not VERSION.fullmatch(version):
        raise PackError(f"Not a semantic version: {version!r}. Use a version like 1.2.0 or 1.2.0-beta.1.")
    return version


def dev_version(project):
    """The version for a local or CI build.

    A clean checkout of the release tag gets the plain version. Anything else adds build
    metadata naming the commit, like 0.2.0+dev.1a2b3c4, and .dirty for uncommitted changes.
    """

    def git(*args):
        try:
            result = subprocess.run(["git", *args], cwd=project.root, capture_output=True, text=True)
        except OSError:
            return ""
        return result.stdout.strip() if result.returncode == 0 else ""

    commit = git("rev-parse", "--short=7", "HEAD")
    if not commit:
        return f"{project.version}+dev"
    dirty = bool(git("status", "--porcelain"))
    if not dirty and f"v{project.version}" in git("tag", "--points-at", "HEAD").split():
        return project.version
    return f"{project.version}+dev.{commit}{'.dirty' if dirty else ''}"


def _require(table, key, kind, where):
    value = table.get(key)
    if type(value) is not kind or (kind is str and not value.strip()) or (kind is int and value <= 0):
        raise PackError(f"pack.toml needs {where}.{key} as a {'positive integer' if kind is int else 'string'}.")
    return value


def validate_lock(lock):
    if lock.get("format") != 1 or not lock.get("mods"):
        raise PackError("mods.lock.json is empty or has an unsupported format.")
    mods = tuple(lock["mods"])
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
        if (
            url.scheme != "https"
            or url.hostname != "cdn.modrinth.com"
            or url.username
            or url.password
            or url.port not in {None, 443}
        ):
            raise PackError(f"{name} must download from the Modrinth CDN.")
        for side in ["client_side", "server_side"]:
            if mod[side] not in {"required", "optional", "unsupported"}:
                raise PackError(f"Invalid {side} value for {name}")
    for mod in mods:
        for dependency in mod["dependencies"]:
            if dependency["dependency_type"] != "required":
                continue
            version, project = dependency.get("version_id"), dependency.get("project_id")
            if (
                (version and version not in versions)
                or (project and project not in projects)
                or not (version or project)
            ):
                raise PackError(f"{mod['title']} needs a mod that isn't locked: {dependency}")
    return mods


def load_project(root=ROOT, lock=None):
    try:
        data = tomllib.loads((root / "pack.toml").read_text())
        pack, game = data.get("pack", {}), data.get("game", {})
        release, server = data.get("release", {}), data.get("server", {})
        slug = _require(pack, "slug", str, "pack")
        name = _require(pack, "name", str, "pack")
        if not re.fullmatch(r"[a-z][a-z0-9_]*", slug):
            raise PackError("pack.slug must be a valid Minecraft namespace, like 'countershaft'.")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ._-]*", name):
            raise PackError("pack.name may only use letters, digits, spaces, dots, dashes and underscores.")
        if lock is None:
            lock = json.loads((root / "mods.lock.json").read_text())
        return Project(
            root=root,
            name=name,
            slug=slug,
            version=check_version(_require(pack, "version", str, "pack")),
            summary=_require(pack, "summary", str, "pack"),
            minecraft=_require(game, "minecraft", str, "game"),
            neoforge=_require(game, "neoforge", str, "game"),
            java=_require(game, "java", int, "game"),
            memory_mib=_require(game, "memory_mib", int, "game"),
            modrinth_project=str(release.get("modrinth_project", "")),
            known_server_errors=tuple(server.get("known_errors", [])),
            mods=validate_lock(lock),
        )
    except (OSError, KeyError, TypeError, ValueError) as error:
        raise PackError(f"Cannot load the pack definition: {error}") from error
