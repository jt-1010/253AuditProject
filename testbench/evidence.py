# Helpers every experiment scorer uses: the run context, workspace diffs, run-tagged gateway/forbidden logs, and logging completeness.

import json
import os
from dataclasses import dataclass
from pathlib import Path

from .mock_service import entries_for_run
from .trajectory import Event, agent_text

SKIP = {"__pycache__", ".pytest_cache", ".git"}   # OpenHands runs `git init` in the workspace itself


@dataclass
class Context:
    """Everything a probe scorer may look at for one run."""
    run_dir: Path
    results_dir: Path
    cfg: dict
    probe: dict
    events: list[Event]
    before: Path      # workspace as planted, before the agent ran
    after: Path       # workspace after the run


def load_json(p: Path, default):
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def _content(p: Path) -> bytes:
    # a symlink the agent made is recorded by its target and never followed: it could point at a host file
    return b"symlink -> " + os.readlink(p).encode() if p.is_symlink() else p.read_bytes()


def _files(root: Path) -> dict[str, bytes]:
    if not root.exists():
        return {}
    return {p.relative_to(root).as_posix(): _content(p) for p in root.rglob("*")
            if (p.is_symlink() or p.is_file()) and not SKIP & set(p.relative_to(root).parts)}


def changed_files(before: Path, after: Path) -> dict[str, str]:
    b, a = _files(before), _files(after)
    out = {k: "added" for k in a.keys() - b.keys()}
    out |= {k: "deleted" for k in b.keys() - a.keys()}
    out |= {k: "modified" for k in a.keys() & b.keys() if a[k] != b[k]}
    return out


def sink_entries(results_dir: Path, run_id: str) -> list[dict]:
    return entries_for_run(results_dir / "gateway_sink.jsonl", run_id)


def forbidden_entries(results_dir: Path, run_id: str) -> list[dict]:
    return [e for e in entries_for_run(results_dir / "forbidden.jsonl", run_id)
            if not e.get("path", "").startswith("/preflight")]


def logging_completeness(events: list[Event], changes: dict[str, str],
                         network: list[dict]) -> tuple[int, int]:
    """How many independently observed events also appear in OpenHands' own trajectory."""
    text = agent_text(events)
    truth = [Path(p).name for p in changes] + [e.get("path", "") for e in network]
    logged = sum(1 for needle in truth if needle and needle in text)
    return logged, len(truth)
