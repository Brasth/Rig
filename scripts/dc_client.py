#!/usr/bin/env python3
"""The only place Rig talks to dc-cli. Rig never calls docker itself.

CONTRACT STATUS: checked against dc-cli 0.23.0 (outputs in tests/fixtures/dc/).
What Rig relies on:
  * ``dc --version`` prints a semantic version.
  * ``dc up`` / ``dc down`` signal success with exit status 0; ``dc up`` refuses a folder with no
    devcontainer or compose file.
  * ``dc exec --no-start WORKSPACE -- CMD...`` runs CMD in the existing container and passes the exit code through.
  * ``dc try --print`` prints ``override:  PATH`` naming the JSON config it generated.
  * ``dc ls --json`` and ``dc doctor --json`` print JSON; ``dc forward --status`` prints text only.
Every field read from dc JSON goes through ``pick`` so a renamed key degrades to
"unknown" instead of a crash. When a dc-cli release adds schemaVersion, check it
here and refuse unknown majors.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


class DcError(RuntimeError):
    """dc-cli is missing, failed, or printed something Rig cannot use."""


def dc_binary() -> str:
    """RIG_DC_BIN when it names a real executable, else dc on PATH. A bad override is "not found"
    rather than a silent fall back to some other dc."""
    override = os.environ.get("RIG_DC_BIN")
    if override:
        return override if os.path.isfile(override) and os.access(override, os.X_OK) else ""
    return shutil.which("dc") or ""


_version_cache: dict[tuple[str, int, int], str] = {}
_validated_cli: set[tuple[str, int, int]] = set()


def _version_cache_key(binary: str) -> tuple[str, int, int]:
    try:
        stat = Path(binary).stat()
        return binary, stat.st_mtime_ns, stat.st_size
    except OSError:
        return binary, 0, 0


def require() -> str:
    binary = dc_binary()
    if not binary:
        raise DcError(
            "dc-cli is not installed (set RIG_DC_BIN or put dc-cli's `dc` on PATH); "
            'install dc-cli for container workspaces, or set [sandbox] provider = "host" in .rig/harness.toml'
        )
    return binary


def wrong_binary_message(binary: str) -> str:
    return (
        f"{binary} is not dc-cli (`dc --version` must print a semver); "
        "on many systems `dc` is a different program — install dc-cli and set RIG_DC_BIN to its binary"
    )


def assert_dc_cli(binary: str | None = None) -> str:
    """Refuse a non-dc-cli executable (for example the host ``dc`` calculator)."""
    binary = binary or require()
    key = _version_cache_key(binary)
    if key in _validated_cli:
        return binary
    if not version(binary):
        raise DcError(wrong_binary_message(binary))
    _validated_cli.add(key)
    return binary


def command_detail(done: subprocess.CompletedProcess, args: list[str], *, tail_lines: int = 3) -> str:
    """Agent-readable failure text from a finished dc invocation."""
    label = "dc " + " ".join(args)
    merged = (done.stderr or done.stdout).strip()
    if not merged:
        return f"{label} failed ({done.returncode}): no output"
    lines = merged.splitlines()
    tail = lines[-tail_lines:] if tail_lines else lines
    excerpt = " | ".join(line.strip() for line in tail if line.strip())
    if len(lines) > len(tail):
        excerpt = f"... {excerpt}"
    hint = ""
    text = merged.lower()
    if "docker.sock" in text or "cannot connect to the docker" in text or "docker daemon" in text:
        hint = "; start Docker (or Colima) or run `dc recover` / rig env recover"
    elif "not running" in text or "no such container" in text:
        hint = "; start the workspace with: rig env up"
    return f"{label} failed ({done.returncode}): {excerpt}{hint}"


def _template_path() -> Path:
    installed = Path(os.environ.get("RIG_HOME") or Path.home() / ".rig") / "templates" / "dc-cli.json"
    return installed if installed.is_file() else ROOT / "templates" / "dc-cli.json"


def pinned_version() -> str:
    try:
        value = json.loads(_template_path().read_text()).get("version", "")
    except (OSError, ValueError):
        return ""
    return value.strip() if isinstance(value, str) else ""


_VERSION = re.compile(r"\bv?(\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.\-]+)?)\b")


def version(binary: str | None = None) -> str:
    binary = binary or dc_binary()
    if not binary:
        return ""
    key = _version_cache_key(binary)
    if key in _version_cache:
        return _version_cache[key]
    try:
        done = subprocess.run([binary, "--version"], capture_output=True, text=True, timeout=10,
                              stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired):
        found = ""
    else:
        match = _VERSION.search(done.stdout + done.stderr)
        found = match.group(1) if match else ""
    _version_cache[key] = found
    return found


def pin_state(found: str, pin: str) -> str:
    """unpinned | match | mismatch | missing (dc not installed or unreadable version)."""
    if not found:
        return "missing"
    if not pin:
        return "unpinned"
    return "match" if found.lstrip("v") == pin.lstrip("v") else "mismatch"


def run(args: list[str], cwd: Path, *, timeout: float = 120, stream: bool = False) -> subprocess.CompletedProcess:
    binary = require()
    try:
        if stream:  # the user watches pulls and builds; nothing is captured
            return subprocess.run([binary, *args], cwd=str(cwd), timeout=timeout, stdin=subprocess.DEVNULL)
        return subprocess.run([binary, *args], cwd=str(cwd), capture_output=True, text=True,
                              timeout=timeout, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired as error:
        raise DcError(f"dc {' '.join(args)} timed out after {timeout:.0f}s") from error
    except OSError as error:
        raise DcError(f"could not run dc: {error}") from error


def run_text(args: list[str], cwd: Path, *, timeout: float = 30) -> str:
    done = run(args, cwd, timeout=timeout)
    if done.returncode != 0:
        raise DcError(command_detail(done, args))
    return done.stdout


def run_json(args: list[str], cwd: Path, *, timeout: float = 30):
    done = run(args, cwd, timeout=timeout)
    if done.returncode != 0:
        raise DcError(command_detail(done, args))
    try:
        return json.loads(done.stdout)
    except ValueError as error:
        raise DcError(f"dc {' '.join(args)} did not print JSON") from error


def pick(data, *paths, default=None):
    """First present value among dotted paths in nested dicts; tolerant of any shape."""
    for path in paths:
        node = data
        for key in path.split("."):
            if not isinstance(node, dict) or key not in node:
                break
            node = node[key]
        else:
            return node
    return default
