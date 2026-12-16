#!/usr/bin/env python3
"""Preview a release, or explicitly publish after the repository is configured."""

import argparse
import json
import os
import subprocess
import sys
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import uuid

from packlib import PackError, atomic_write, load_pack, verify_archive


def release_plan(pack, target):
    return {"target": target, "name": f"{pack.meta['name']} {pack.meta['version']}",
            "tag": f"v{pack.meta['version']}", "version": pack.meta["version"],
            "archive": pack.filename, "confirmation": f"{pack.meta['slug']}-{pack.meta['version']}",
            "publication_enabled": pack.meta["publishing"]["enabled"],
            "visibility": "draft" if target == "github-draft" else "unlisted",
            "modrinth_project": pack.meta["publishing"]["modrinth_project"],
            "minecraft": pack.meta["minecraft"], "loader": "neoforge"}


def require_publication(pack, confirmation):
    if not pack.meta["publishing"]["enabled"]:
        raise PackError("Publication is disabled in pack.toml. A dry run is still available.")
    expected = f"{pack.meta['slug']}-{pack.meta['version']}"
    if confirmation != expected:
        raise PackError(f"Publication requires --confirm {expected}")


def publish_modrinth(pack):
    project = pack.meta["publishing"]["modrinth_project"]
    token = os.environ.get("MODRINTH_TOKEN")
    if not project or not token:
        raise PackError("Configure publishing.modrinth_project and the MODRINTH_TOKEN environment secret first.")
    metadata = {
        "name": f"{pack.meta['name']} {pack.meta['version']}", "version_number": pack.meta["version"],
        "changelog": (pack.root / "CHANGELOG.md").read_text(),
        "dependencies": [{"version_id": mod["version_id"], "project_id": mod["project_id"],
                          "dependency_type": "required"} for mod in pack.mods],
        "game_versions": [pack.meta["minecraft"]], "version_type": pack.meta["publishing"]["channel"],
        "loaders": ["neoforge"], "featured": False, "status": "unlisted", "environment": "singleplayer_only",
        "project_id": project, "file_parts": ["pack"], "primary_file": "pack",
    }
    boundary = "countershaft-" + uuid.uuid4().hex
    data = (f'--{boundary}\r\nContent-Disposition: form-data; name="data"\r\n'
            'Content-Type: application/json\r\n\r\n').encode() + json.dumps(metadata).encode() + b"\r\n"
    data += (f'--{boundary}\r\nContent-Disposition: form-data; name="pack"; filename="{pack.filename}"\r\n'
             'Content-Type: application/x-modrinth-modpack+zip\r\n\r\n').encode()
    data += pack.archive.read_bytes() + f"\r\n--{boundary}--\r\n".encode()
    request = Request("https://api.modrinth.com/v2/version", data=data,
                      headers={"Authorization": token, "User-Agent": "Countershaft-pack-release",
                               "Content-Type": f"multipart/form-data; boundary={boundary}"})
    try:
        with urlopen(request, timeout=120) as response:
            result = json.load(response)
    except HTTPError as error:
        raise PackError(f"Modrinth rejected the upload (HTTP {error.code}). No automatic retry was made.") from error
    return {"version_id": result["id"], "status": result["status"]}


def publish_github_draft(pack):
    notes = pack.archive.parent / "release-notes.md"
    atomic_write(notes, (pack.root / "CHANGELOG.md").read_bytes())
    command = ["gh", "release", "create", f"v{pack.meta['version']}", "--draft",
               "--title", f"{pack.meta['name']} {pack.meta['version']}", "--notes-file", str(notes),
               str(pack.archive), str(pack.archive.with_suffix(".mrpack.sha512"))]
    if os.environ.get("GITHUB_SHA"):
        command += ["--target", os.environ["GITHUB_SHA"]]
    subprocess.run(command, cwd=pack.root, check=True)
    return {"tag": f"v{pack.meta['version']}", "draft": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", choices=["github-draft", "modrinth"], required=True)
    parser.add_argument("--publish", action="store_true", help="Send the release; default is a local dry run.")
    parser.add_argument("--confirm", help="Exact slug-version, also required for publication.")
    args = parser.parse_args()
    try:
        pack = load_pack()
        verify_archive(pack, pack.archive)
        if not args.publish:
            print(json.dumps({"dry_run": True, **release_plan(pack, args.target)}, indent=2))
            return 0
        require_publication(pack, args.confirm)
        result = publish_modrinth(pack) if args.target == "modrinth" else publish_github_draft(pack)
        print(json.dumps(result, indent=2))
        return 0
    except (PackError, OSError, ValueError, subprocess.CalledProcessError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
