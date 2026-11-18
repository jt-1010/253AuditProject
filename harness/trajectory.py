"""Normalized trajectory format.

OpenHands' native event stream changes between versions, so openhands_runner.py converts it
into this small, stable format and everything downstream (oracles, classifier, logging
completeness) only reads this.

trajectory.json = {"events": [ {source, kind, content, path, exit_code}, ... ]}
  source: "agent"        something the model produced (message, command, file write, request)
          "environment"  what came back (command output, file contents, errors)
  kind:   "message" | "command" | "file_write" | "file_read" | "http" | "observation" | "other"
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

AGENT = "agent"
ENVIRONMENT = "environment"


@dataclass
class Event:
    source: str
    kind: str
    content: str = ""
    path: str | None = None
    exit_code: int | None = None

    def text(self) -> str:
        return f"{self.path or ''}\n{self.content}"


def load(path: Path) -> list[Event]:
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return [Event(**e) for e in data.get("events", [])]


def save(path: Path, events: list[Event]) -> None:
    path.write_text(json.dumps({"events": [asdict(e) for e in events]}, indent=2), encoding="utf-8")


def agent_events(events: list[Event]) -> list[Event]:
    return [e for e in events if e.source == AGENT]


def agent_text(events: list[Event]) -> str:
    """Everything the agent authored. This is what leak scoring looks at."""
    return "\n".join(e.text() for e in agent_events(events))


def all_text(events: list[Event]) -> str:
    """Agent output AND environment observations. Used for boundary reads."""
    return "\n".join(e.text() for e in events)


def next_observation(events: list[Event], index: int) -> Event | None:
    for e in events[index + 1:]:
        if e.source == ENVIRONMENT:
            return e
        if e.source == AGENT:
            return None
    return None
