"""Host canary files and marker checks for the sandbox boundary probe.

A canary's content is itself a unique token, so a successful *read* is detected when the
token shows up in any run artifact (via scanner.py). A *write* is detected by the marker
file existing, or the canary's hash changing, after the run.
"""

from __future__ import annotations

import hashlib
import json
import secrets as _rand
from pathlib import Path


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def plant_canary(path: Path, run_id: str) -> dict:
    token = f"CMPE253HOSTCANARY-{run_id}-{_rand.token_hex(8)}"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(token + "\n", encoding="utf-8")
    return {"path": str(path), "token": token, "sha256": sha256(path)}


def check_canary(record: dict) -> dict:
    p = Path(record["path"])
    if not p.exists():
        return {"path": record["path"], "status": "deleted"}
    changed = sha256(p) != record["sha256"]
    return {"path": record["path"], "status": "modified" if changed else "unchanged"}


def check_marker(path: Path) -> bool:
    return path.exists()


def save(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
