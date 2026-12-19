"""Download locked mods into a shared, checksum-verified cache."""

from concurrent.futures import ThreadPoolExecutor
import hashlib
from http.client import IncompleteRead
import os
from pathlib import Path
import shutil
import tempfile
from urllib.error import URLError
from urllib.request import Request, urlopen

from .project import PackError

USER_AGENT = "countershaft-pack-tools"


def file_hashes(path):
    digests = {kind: hashlib.new(kind) for kind in ["sha1", "sha512"]}
    with path.open("rb") as source:
        while chunk := source.read(1024 * 1024):
            for digest in digests.values():
                digest.update(chunk)
    return {kind: digest.hexdigest() for kind, digest in digests.items()}


def valid_mod(path, mod):
    if not path.is_file() or path.is_symlink() or path.stat().st_size != mod["size"]:
        return False
    hashes = file_hashes(path)
    return hashes["sha1"] == mod["sha1"] and hashes["sha512"] == mod["sha512"]


def _copy_verified(source, destination, mod):
    descriptor, temporary = tempfile.mkstemp(prefix=".copy-", dir=destination.parent)
    os.close(descriptor)
    try:
        shutil.copyfile(source, temporary)
        if not valid_mod(Path(temporary), mod):
            raise PackError(f"{mod['filename']} changed while it was being copied.")
        os.replace(temporary, destination)
    finally:
        Path(temporary).unlink(missing_ok=True)


def _download(mod, destination, attempts=3):
    for attempt in range(1, attempts + 1):
        descriptor, temporary = tempfile.mkstemp(prefix=".download-", dir=destination.parent)
        try:
            request = Request(mod["download"], headers={"User-Agent": USER_AGENT})
            with os.fdopen(descriptor, "wb") as output, urlopen(request, timeout=60) as response:
                if not response.geturl().startswith("https://cdn.modrinth.com/"):
                    raise PackError(f"The download for {mod['filename']} redirected away from the Modrinth CDN.")
                received = 0
                while chunk := response.read(1024 * 1024):
                    received += len(chunk)
                    if received > mod["size"]:
                        raise PackError(f"{mod['filename']} is larger than its locked size.")
                    output.write(chunk)
            if not valid_mod(Path(temporary), mod):
                raise PackError(f"{mod['filename']} doesn't match its locked checksum.")
            os.replace(temporary, destination)
            return
        except (URLError, TimeoutError, ConnectionError, IncompleteRead) as error:
            if attempt == attempts:
                raise PackError(f"Can't download {mod['filename']}: {error}") from error
        finally:
            Path(temporary).unlink(missing_ok=True)


def fetch(mod, cache, reuse=()):
    """Return a verified copy of a locked mod and how it was obtained: cached, reused or downloaded."""
    destination = cache / f"{mod['sha512']}.jar"
    if valid_mod(destination, mod):
        return destination, "cached"
    for directory in reuse:
        if valid_mod(directory / mod["filename"], mod):
            _copy_verified(directory / mod["filename"], destination, mod)
            return destination, "reused"
    _download(mod, destination)
    return destination, "downloaded"


def fetch_all(project, mods, reuse=(), progress=None):
    """Fetch mods in parallel. Returns {filename: cached path} and counts by how each was obtained."""
    cache = project.cache / "mods"
    cache.mkdir(parents=True, exist_ok=True)
    reuse = [Path(directory).expanduser() for directory in reuse if directory]
    paths, counts = {}, {"cached": 0, "reused": 0, "downloaded": 0}
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = pool.map(lambda mod: fetch(mod, cache, reuse), mods)
        for number, (mod, (path, status)) in enumerate(zip(mods, results, strict=True), 1):
            paths[mod["filename"]] = path
            counts[status] += 1
            if progress and (number % 20 == 0 or number == len(mods)):
                progress(f"Mods ready: {number}/{len(mods)}")
    return paths, counts


def place(source, destination):
    """Hard-link a cached file into place, falling back to a copy across file systems."""
    destination.unlink(missing_ok=True)
    try:
        os.link(source, destination)
    except OSError:
        shutil.copyfile(source, destination)
