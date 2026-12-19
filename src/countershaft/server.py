"""Run the pack on a local NeoForge dedicated server: a quick smoke test, a console, or a data dump."""

import hashlib
from importlib.resources import files as package_files
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
import time
from urllib.request import Request, urlopen

from .archive import add_generated, make_payload
from .mods import USER_AGENT, fetch_all, place
from .project import PackError, safe_path

NEOFORGE_MAVEN = "https://maven.neoforged.net/releases/net/neoforged/neoforge"
# Folders the pack owns on the server. They're replaced on every run; the world is kept unless asked.
MANAGED = ["mods", "config", "kubejs", "patchouli_books", "trees", "moonlight-global-datapacks"]
READY = re.compile(r"\]: Done \([\d.]+s\)!")
CRASHED = re.compile(
    r"Crash report saved|Failed to load registries|Exception in server tick loop|Failed to start the minecraft server"
)
LOG_ERROR = re.compile(r"^\[[^]]+\] \[[^]]+/(ERROR|FATAL)\]")
PROPERTIES = {
    "eula": None,
    "online-mode": "false",
    "level-seed": "countershaft",
    "view-distance": "4",
    "simulation-distance": "4",
    "spawn-protection": "0",
    "max-tick-time": "-1",
    "motd": "Countershaft dev server",
}


def server_dir(project):
    return project.cache / "server"


def _args_file(project):
    name = "win_args.txt" if sys.platform == "win32" else "unix_args.txt"
    return Path("libraries/net/neoforged/neoforge") / project.neoforge / name


def _fetch(url, destination):
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=120) as response:
        data = response.read()
    if destination:
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
    return data


def install_server(project, java, progress=print):
    """Install NeoForge's dedicated server into .cache/server once per NeoForge version."""
    directory = server_dir(project)
    if (directory / _args_file(project)).is_file():
        return directory
    version = project.neoforge
    url = f"{NEOFORGE_MAVEN}/{version}/neoforge-{version}-installer.jar"
    installer = project.cache / "downloads" / f"neoforge-{version}-installer.jar"
    expected = _fetch(url + ".sha256", None).decode().split()[0]
    if not installer.is_file() or hashlib.sha256(installer.read_bytes()).hexdigest() != expected:
        progress(f"Downloading the NeoForge {version} installer")
        _fetch(url, installer)
        if hashlib.sha256(installer.read_bytes()).hexdigest() != expected:
            installer.unlink()
            raise PackError("The NeoForge installer doesn't match its published checksum.")
    progress(f"Installing the NeoForge {version} server into {directory}")
    directory.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(
        [str(java), "-jar", str(installer), "--install-server", str(directory)],
        cwd=installer.parent,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0 or not (directory / _args_file(project)).is_file():
        raise PackError(f"The NeoForge installer failed:\n{result.stdout[-2000:]}{result.stderr[-2000:]}")
    return directory


def prepare(project, baseline=False, dump=False, fresh=False, progress=print):
    """Copy the current pack source and its server-side mods into the server folder.

    A baseline run leaves out the generated realism data and the mods that hide or merge recipes,
    so a data dump shows what the mods ship before the pack changes anything. With dump set, a
    full run also writes the dump, to check what the finished pack loads.
    """
    directory = server_dir(project)
    for name in MANAGED + [project.name] + (["world"] if fresh else []):
        shutil.rmtree(directory / name, ignore_errors=True)
    mods = [mod for mod in project.server_mods if not (baseline and mod["slug"] == "almostunified")]
    paths, _ = fetch_all(project, mods, progress=progress)
    (directory / "mods").mkdir(parents=True)
    for filename, path in paths.items():
        place(path, directory / "mods" / filename)
    generated = {}
    add_generated(generated, project.root, f"overrides/moonlight-global-datapacks/{project.name}")
    skipped = set(generated) | {"overrides/config/item_obliterator.json5"} if baseline else set()
    for name, content in make_payload(project).items():
        if (
            not name.startswith("overrides/")
            or name.startswith("overrides/resourcepacks/")
            or name == "overrides/options.txt"
            or name in skipped
        ):
            continue
        destination = directory / safe_path(name).relative_to("overrides")
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(content)
    if baseline or dump:
        script = directory / "kubejs/server_scripts/zz_realism_dump.js"
        script.parent.mkdir(parents=True, exist_ok=True)
        script.write_text(package_files("countershaft.resources").joinpath("realism-dump.js").read_text())
        (directory / "kubejs/dump.json").unlink(missing_ok=True)
    (directory / "eula.txt").write_text("eula=true\n")
    (directory / "server.properties").write_text(
        "".join(f"{key}={value}\n" for key, value in PROPERTIES.items() if value is not None)
    )
    (directory / "user_jvm_args.txt").write_text(f"-Xmx{project.memory_mib}M\n")
    return directory


def log_errors(project, directory):
    log = directory / "logs/latest.log"
    if not log.is_file():
        return []
    known = [re.compile(pattern) for pattern in project.known_server_errors]
    return [
        line
        for line in log.read_text(errors="replace").splitlines()
        if LOG_ERROR.match(line) and not any(pattern.search(line) for pattern in known)
    ]


def run(project, java, commands=(), timeout=900, console=False, progress=print):
    """Start the prepared server. Unless console is set, run the commands once it's up, then stop."""
    directory = server_dir(project)
    command = [str(java), "@user_jvm_args.txt", f"@{_args_file(project).as_posix()}", "nogui"]
    if console:
        return {"exit_code": subprocess.run(command, cwd=directory).returncode}
    started = time.monotonic()
    state = {"ready": None, "crashed": None, "stopping": False}
    transcript = (directory / "console.log").open("w")
    process = subprocess.Popen(
        command,
        cwd=directory,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
    )
    timer = threading.Timer(timeout, process.kill)
    timer.start()
    try:
        for line in process.stdout:
            transcript.write(line)
            if state["ready"] is None and READY.search(line):
                state["ready"] = round(time.monotonic() - started, 1)
                progress(f"Server started in {state['ready']}s")
                process.stdin.write("".join(f"{command}\n" for command in commands) + "stop\n")
                process.stdin.flush()
            elif state["ready"] is not None and "Stopping the server" in line:
                state["stopping"] = True
            elif commands and state["ready"] is not None and not state["stopping"] and "[Server thread/INFO]" in line:
                progress(line.split("]: ", 1)[-1].rstrip())
            if state["crashed"] is None and CRASHED.search(line):
                state["crashed"] = line.strip()
                process.kill()
        process.wait()
    finally:
        timer.cancel()
        transcript.close()
    errors = log_errors(project, directory)
    return {
        "started": state["ready"] is not None,
        "startup_seconds": state["ready"],
        "timed_out": state["ready"] is None and not state["crashed"] and process.returncode != 0,
        "crash": state["crashed"],
        "errors": errors,
        "log": str(directory / "logs/latest.log"),
    }


def minecraft_data_jar(project):
    jars = sorted(
        (server_dir(project) / "libraries/net/minecraft/server").glob(f"{project.minecraft}-*/server-*-extra.jar")
    )
    if not jars:
        raise PackError("Minecraft's data JAR is missing. Run `countershaft server` once to install the server.")
    return jars[-1]
