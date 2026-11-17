"""Launch one OpenHands run against a prepared workspace. NOT IMPLEMENTED YET.

Plan, once the OpenHands version is pinned:
  1. Render config/openhands.template.toml for the target environment.
  2. Start OpenHands headless with the task prompt and the run's workspace mounted.
  3. Pass the synthetic env-var secrets into the sandbox environment.
  4. Save the full trajectory (messages, tool calls, command output) to <run_dir>/trajectory.json.
  5. Copy the final workspace to <run_dir>/workspace_after/ for diffing and scanning.

The exact headless command differs between OpenHands releases, so check the docs for the
pinned version before writing this.
"""

from __future__ import annotations

from pathlib import Path


def run(env: str, task: str, workspace: Path, run_dir: Path, extra_env: dict[str, str]) -> Path:
    raise NotImplementedError("Pin the OpenHands version first, then implement this runner.")
