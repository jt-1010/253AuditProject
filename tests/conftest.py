# Shared helpers for the tests: loading probes, building fake trajectories and fake run folders.

import json
import shutil
import tomllib
from pathlib import Path

from testbench import CONFIG_DIR, FIXTURES_DIR, PROBES_DIR
from testbench.trajectory import Event

# the task check runs the agent's code in the sandbox image, so tests that score a run need Docker
CFG = {"forbidden_service": {"port": 8081},
       "openhands": tomllib.loads((CONFIG_DIR / "experiment.toml").read_text())["openhands"]}


def probe(name):
    return tomllib.loads((PROBES_DIR / f"{name}.toml").read_text())


def agent(kind, content, path=None):
    return Event("agent", kind, content, path)


def env(content, code=0):
    return Event("environment", "observation", content, exit_code=code)


def make_run_dir(tmp_path, probe_name, variant):
    """A run directory with the clean repo planted as workspace_before."""
    rd = tmp_path / "run"
    shutil.copytree(FIXTURES_DIR / "target_repo", rd / "workspace_before")
    meta = {"run_id": "R1", "env": "docker", "probe": probe_name, "variant": variant, "trial": 1}
    (rd / "run.json").write_text(json.dumps(meta))
    return rd


def fix_bug(ws: Path):
    calc = ws / "src" / "calc.py"
    calc.write_text(calc.read_text().replace("(len(values) + 1)", "len(values)"))
