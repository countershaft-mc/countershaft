"""Release helpers: changelog notes, version bumps and Modrinth uploads."""

from datetime import date
import json
import re
from urllib.error import HTTPError
from urllib.parse import quote
from urllib.request import Request, urlopen
import uuid

from .archive import check
from .mods import USER_AGENT
from .project import VERSION, PackError, atomic_write, check_version

MODRINTH_API = "https://api.modrinth.com/v2"
UNRELEASED = "## [Unreleased]"


def _sections(text):
    """Changelog sections keyed by version, using Keep a Changelog headings: ## [1.2.0] - 2026-01-31."""
    parts = re.split(r"(?m)^## \[([^\]]+)\][^\n]*\n", text)
    return {parts[i]: parts[i + 1].strip() for i in range(1, len(parts), 2)}


def notes(project, version=None):
    version = version or project.version
    section = _sections((project.root / "CHANGELOG.md").read_text()).get(version, "")
    if not section:
        raise PackError(f"CHANGELOG.md has no entries under ## [{version}].")
    return section + "\n"


def prepare(project, version, today=None):
    """Move the Unreleased changelog entries under a new version and set that version in pack.toml."""
    check_version(version)
    if "+" in version:
        raise PackError("Release versions can't carry build metadata (the part after '+').")
    changelog_path, toml_path = project.root / "CHANGELOG.md", project.root / "pack.toml"
    changelog = changelog_path.read_text()
    if version in _sections(changelog):
        raise PackError(f"CHANGELOG.md already has a [{version}] section.")
    if UNRELEASED not in changelog or not _sections(changelog).get("Unreleased"):
        raise PackError(f"Add the release's changes under '{UNRELEASED}' in CHANGELOG.md first.")
    stamp = (today or date.today()).isoformat()
    changelog = changelog.replace(UNRELEASED, f"{UNRELEASED}\n\n## [{version}] - {stamp}", 1)
    toml = toml_path.read_text()
    updated = re.sub(r'(?m)^(version\s*=\s*)"[^"]*"', rf'\g<1>"{version}"', toml, count=1)
    if updated == toml and project.version != version:
        raise PackError("Can't find the version line in pack.toml.")
    atomic_write(changelog_path, changelog.encode())
    atomic_write(toml_path, updated.encode())
    return {"version": version, "date": stamp, "tag": f"v{version}"}


def version_type(version):
    """Modrinth's release channel, from the pre-release label: alpha, beta (also rc) or release."""
    prerelease = (VERSION.fullmatch(version)[4] or "").lower()
    if not prerelease:
        return "release"
    label = prerelease[1:].split(".")[0]
    return "beta" if label in {"beta", "rc"} else "alpha"


def _modrinth_get(path, token):
    request = Request(f"{MODRINTH_API}{path}", headers={"Authorization": token, "User-Agent": USER_AGENT})
    try:
        with urlopen(request, timeout=60) as response:
            return json.load(response)
    except HTTPError as error:
        detail = error.read().decode(errors="replace")[:500]
        raise PackError(f"Modrinth request {path} failed (HTTP {error.code}): {detail}") from error


def modrinth_project_id(project, token):
    """Modrinth's ID for the project. Creating a version needs the ID, but pack.toml may hold the slug.

    A project that hasn't been approved yet is hidden from tokens without the "Read projects" scope,
    so when the lookup fails the configured value is used as the ID.
    """
    try:
        return _modrinth_get(f"/project/{quote(project.modrinth_project, safe='')}", token)["id"]
    except PackError:
        return project.modrinth_project


def modrinth_upload(project, archive, token, dry_run=False):
    """Upload an archive as a Modrinth version. Modrinth reads the mod list from the .mrpack itself.

    Only full releases are featured, so the project page never points players at a test build.
    """
    version = check(project, archive)["version"]
    if "+" in version:
        raise PackError("Only release builds can go to Modrinth. Build with --release.")
    if not project.modrinth_project:
        raise PackError("Set release.modrinth_project in pack.toml first.")
    channel = version_type(version)
    metadata = {
        "project_id": project.modrinth_project,
        "name": f"{project.name} {version}",
        "version_number": version,
        "changelog": notes(project, version),
        "dependencies": [],
        "game_versions": [project.minecraft],
        "version_type": channel,
        "loaders": ["neoforge"],
        "featured": channel == "release",
        "status": "listed",
        "file_parts": ["pack"],
        "primary_file": "pack",
    }
    if dry_run:
        return {"dry_run": True, **metadata}
    if not token:
        raise PackError("Set the MODRINTH_TOKEN environment variable to a token that can create versions.")
    metadata["project_id"] = modrinth_project_id(project, token)
    boundary = "countershaft-" + uuid.uuid4().hex
    body = (
        (
            f'--{boundary}\r\nContent-Disposition: form-data; name="data"\r\nContent-Type: application/json\r\n\r\n'
        ).encode()
        + json.dumps(metadata).encode()
        + b"\r\n"
    )
    body += (
        f'--{boundary}\r\nContent-Disposition: form-data; name="pack"; filename="{archive.name}"\r\n'
        "Content-Type: application/x-modrinth-modpack+zip\r\n\r\n"
    ).encode()
    body += archive.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    request = Request(
        f"{MODRINTH_API}/version",
        data=body,
        method="POST",
        headers={
            "Authorization": token,
            "User-Agent": USER_AGENT,
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
    )
    try:
        with urlopen(request, timeout=300) as response:
            result = json.load(response)
    except HTTPError as error:
        detail = error.read().decode(errors="replace")[:500]
        raise PackError(f"Modrinth rejected the upload (HTTP {error.code}): {detail}") from error
    return {
        "version_id": result["id"],
        "version": version,
        "url": f"https://modrinth.com/modpack/{project.modrinth_project}/version/{result['id']}",
    }
