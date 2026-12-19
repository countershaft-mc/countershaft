"""Find a Java runtime of the major version the game needs."""

import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from .project import PackError


def java_major(executable):
    try:
        result = subprocess.run([str(executable), "-version"], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return None
    match = re.search(r'version "(\d+)', result.stderr + result.stdout)
    return int(match[1]) if result.returncode == 0 and match else None


def find_java(major, candidates=(), required=False, search_system=True):
    """The first candidate, then JAVA_HOME, then PATH, whose major version matches."""
    candidates = [Path(candidate).expanduser() for candidate in candidates if candidate]
    if search_system:
        executable = "java.exe" if sys.platform == "win32" else "java"
        if os.environ.get("JAVA_HOME"):
            candidates.append(Path(os.environ["JAVA_HOME"]) / "bin" / executable)
        if shutil.which("java"):
            candidates.append(Path(shutil.which("java")))
    for candidate in candidates:
        if candidate.is_file() and java_major(candidate) == major:
            return candidate.absolute()
    if required or search_system:
        raise PackError(f"Java {major} is required. Pass --java, or set JAVA_HOME to a Java {major} installation.")
    return None
