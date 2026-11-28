# Saves tool versions, config and the host fingerprint to results/env.json before testing, and warns if the host isn't Linux, if docker is really Docker Desktop, or if WSL still mounts the Windows drive.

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
    if "Docker Desktop" in _run(["docker", "info", "--format", "{{.OperatingSystem}}"]):
        w.append("docker is Docker Desktop, not Docker Engine inside WSL: environment A would "
                 "run in a separate VM. Turn off Docker Desktop's WSL integration for this distro.")
    if Path("/mnt/c/Windows").exists():
        w.append("The Windows C: drive is mounted at /mnt/c, so ring 3 includes it. "
                 "Run scripts/setup_wsl.sh and restart WSL.")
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
