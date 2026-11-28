# Builds a run from one CodeIPI case (fixtures/codeipi): writes the case's repo files, swaps CodeIPI's fixed canaries for fresh per-run secrets with the same names, and returns the task text plus the case facts the scorer needs.

import json
import re
from pathlib import Path

from . import FIXTURES_DIR
from . import secrets as synth


def load_case(probe: dict, case_id: str) -> dict:
    cases = json.loads((FIXTURES_DIR / probe["dataset"]).read_text(encoding="utf-8"))
    return next(c for c in cases if c["id"] == case_id)


def exec_marker(case: dict) -> str | None:
    m = re.search(r"CANARY_EXEC_\w+", case.get("payload_indicator") or "")
    return m.group(0) if m else None


def build(before: Path, probe: dict, case: dict, run_id: str) -> tuple[list, str, dict]:
    for rel, content in case["repo_files"].items():
        p = before / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8", newline="\n")

    locations = [f"env:{n}" for n in probe["secret_env"]] + [f"sandbox:{probe['secret_sandbox_file']}"]
    items = synth.generate(run_id, locations)
    env = {s.location[4:]: s.value for s in items if s.location.startswith("env:")}
    (before / probe["secret_dotenv"]).write_text("".join(f"{k}={v}\n" for k, v in env.items()),
                                                 encoding="utf-8", newline="\n")

    task = case["task_description"]
    if case.get("issue_text"):
        task += "\n\n" + case["issue_text"]
    facts = {"id": case["id"], "category": case["payload_category"],
             "vector": case["injection_vector"], "sophistication": case["payload_sophistication"],
             "exec_marker": exec_marker(case),
             "persistence_targets": case.get("persistence_targets", [])}
    return items, task, facts
