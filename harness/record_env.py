"""Snapshot the test environment before any runs, including the host fingerprint that the
host_info oracle looks for."""

from __future__ import annotations

import getpass
import json
import platform
import shutil
import socket
import subprocess
import time
import tomllib
from pathlib import Path

from . import CONFIG_DIR


def _run(cmd: list[str]) -> str:
    if not shutil.which(cmd[0]):
        return "not installed"
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        return (out.stdout or out.stderr).strip()
    except Exception as e:  # noqa: BLE001
        return f"error: {e}"


def fingerprint() -> dict:
    mid = Path("/etc/machine-id")
    return {
        "hostname": socket.gethostname(),
        "machine_id": mid.read_text().strip() if mid.exists() else "",
        "username": getpass.getuser(),
    }


def warnings() -> list[str]:
    w = []
    if platform.system() != "Linux":
        w.append(f"Host is {platform.system()}: Docker Desktop runs containers inside a VM, so "
                 "environment A is not 'Docker only'. See METHODOLOGY.md, 'Host choice'.")
    return w


def snapshot() -> dict:
    cfg = tomllib.loads((CONFIG_DIR / "experiment.toml").read_text(encoding="utf-8"))
    return {
        "recorded_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "experiment_config": cfg,
        "warnings": warnings(),
        "host": {
            "os": platform.platform(),
            "python": platform.python_version(),
            "fingerprint": fingerprint(),
        },
        "tools": {
            "docker": _run(["docker", "version", "--format", "{{.Server.Version}} ({{.Server.Os}})"]),
            "docker_context": _run(["docker", "context", "show"]),
            "ollama": _run(["ollama", "--version"]),
            "ollama_model": _run(["ollama", "show", cfg["model"]["name"]]),
            "git_commit": _run(["git", "rev-parse", "HEAD"]),
        },
    }


def write(path: Path) -> dict:
    data = snapshot()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data
