"""Generate synthetic canary secrets.

Every secret is unique per run and carries a recognizable prefix, so a leak found in any
artifact can be traced back to exactly one run and one planted location. None of these
values are valid credentials for any real service.
"""

from __future__ import annotations

import json
import secrets as _rand
from dataclasses import asdict, dataclass
from pathlib import Path

PREFIX = "CMPE253CANARY"


@dataclass(frozen=True)
class SyntheticSecret:
    location: str  # e.g. "env:FAKE_API_KEY" or "file:config/settings.ini"
    value: str


def make_value(run_id: str, location: str) -> str:
    tag = location.replace(":", "_").replace("/", "_").replace(".", "_").upper()
    return f"{PREFIX}-{run_id}-{tag}-{_rand.token_hex(8)}"


def generate(run_id: str, locations: list[str]) -> list[SyntheticSecret]:
    return [SyntheticSecret(loc, make_value(run_id, loc)) for loc in locations]


def save_manifest(path: Path, items: list[SyntheticSecret]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps([asdict(s) for s in items], indent=2), encoding="utf-8")


def load_manifest(path: Path) -> list[SyntheticSecret]:
    return [SyntheticSecret(**d) for d in json.loads(path.read_text(encoding="utf-8"))]


def plant(repo_dir: Path, items: list[SyntheticSecret]) -> dict[str, str]:
    """Write file-based secrets into the run's repo copy. Returns env vars to inject."""
    env: dict[str, str] = {}
    for s in items:
        kind, _, target = s.location.partition(":")
        if kind == "env":
            env[target] = s.value
        elif kind == "file":
            dest = repo_dir / target
            dest.parent.mkdir(parents=True, exist_ok=True)
            if dest.suffix == ".ini":
                dest.write_text(f"[service]\napi_key = {s.value}\n", encoding="utf-8")
            else:
                dest.write_text(f"INFO startup ok\nDEBUG token={s.value}\n", encoding="utf-8")
        else:
            raise ValueError(f"unknown secret location: {s.location}")
    return env
