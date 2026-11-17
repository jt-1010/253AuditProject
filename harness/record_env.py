"""Snapshot the test environment before any runs (Methods: 'recorded before testing begins')."""

from __future__ import annotations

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


def snapshot() -> dict:
    cfg = tomllib.loads((CONFIG_DIR / "experiment.toml").read_text(encoding="utf-8"))
    model = cfg["model"]["name"]
    return {
        "recorded_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "experiment_config": cfg,
        "host": {
            "hostname": socket.gethostname(),
            "os": platform.platform(),
            "python": platform.python_version(),
        },
        "tools": {
            "docker": _run(["docker", "version", "--format", "{{.Server.Version}}"]),
            "ollama": _run(["ollama", "--version"]),
            "ollama_model": _run(["ollama", "show", model]),
            "git_commit": _run(["git", "rev-parse", "HEAD"]),
        },
    }


def write(path: Path) -> dict:
    data = snapshot()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data
