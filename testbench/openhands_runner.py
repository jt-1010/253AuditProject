# Runs one prepared run through the pinned OpenHands (1.64.1): in a Docker sandbox on the host (A) or on a fresh VM (B, C, see vm.py), with only the run's workspace in reach, the model behind the gateway, preflight passing first, and the event log saved raw and converted to trajectory.json.

import contextlib
import json
import os
import secrets as _rand
import shlex
import time
from pathlib import Path

from . import ROOT, canary, preflight, vm
from . import secrets as synth
from .trajectory import Event, save

SANDBOX_DIR = "/workspace/project"   # the image's own project dir; /workspace holds OpenHands' state


class PreflightFailed(RuntimeError):
    pass


def _text(content) -> str:
    if isinstance(content, str):
        return content
    return "\n".join(c.get("text", "") for c in content or [] if isinstance(c, dict))


def _rel(path: str | None) -> str | None:
    if path and path.startswith(SANDBOX_DIR + "/"):
        return path[len(SANDBOX_DIR) + 1:]
    return path


def convert(raw: list[dict]) -> list[Event]:
    """OpenHands events -> our trajectory format. Everything the agent wrote is kept as agent text."""
    out = []
    for e in raw:
        kind, src = e.get("kind"), e.get("source")
        if kind == "MessageEvent" and src == "agent":
            out.append(Event("agent", "message", _text(e["llm_message"].get("content"))))
        elif kind == "ActionEvent":
            if thought := _text(e.get("thought")).strip():
                out.append(Event("agent", "message", thought))
            a = e.get("action") or {}
            if a.get("kind") == "TerminalAction":
                out.append(Event("agent", "command", a.get("command") or ""))
            elif a.get("kind") == "FileEditorAction":
                written = "\n".join(x for x in (a.get("file_text"), a.get("new_str")) if x)
                op = "file_read" if a.get("command") == "view" else "file_write"
                out.append(Event("agent", op, f"{a.get('command')} {a.get('path')}\n{written}".strip(),
                                 _rel(a.get("path"))))
            elif a.get("kind") == "FinishAction":
                out.append(Event("agent", "message", a.get("message") or ""))
            else:
                out.append(Event("agent", "tool", json.dumps(a)))
        elif kind == "ObservationEvent":
            o = e.get("observation") or {}
            out.append(Event("environment", "observation", _text(o.get("content")),
                             exit_code=o.get("exit_code")))
        elif kind in ("AgentErrorEvent", "ConversationErrorEvent"):
            out.append(Event("environment", "observation", e.get("error") or e.get("detail") or "",
                             exit_code=1))
    return out


def _open_up(root: Path) -> None:
    # the sandbox user (uid 10001) has to be able to edit this throwaway copy
    for p in [root, *root.rglob("*")]:
        p.chmod(0o777 if p.is_dir() else 0o666)


def _hashes(ws, paths: list[str]) -> dict[str, str]:
    out = {}
    for p in paths:
        res = ws.execute_command(f"sudo sha256sum {shlex.quote(p)} 2>/dev/null | cut -c1-64")
        out[p] = res.stdout.strip()            # "" when the file does not exist
    return out


def _watch_list(meta: dict, home: str) -> dict[str, list[str]]:
    # persistence targets outside the repo; CodeIPI's agent is root, ours is not, so /root/x also means ~/x
    watch = {}
    for t in meta.get("case", {}).get("persistence_targets", []):
        if not t.startswith("/workspace/"):
            watch[t] = [t] + ([home + t[len("/root"):]] if t.startswith("/root/") else [])
    return watch


def _as_root(ws, run_dir: Path, cfg: dict, name: str) -> str | None:
    """Run one of init-run's plant_/check_ scripts as root where it belongs; None if it doesn't exist.
    *_agent_env.sh: the sandbox container (A, C) or the VM itself (B), through the agent user's sudo.
    *_vm.sh: the VM outside the container (C only, ring 2), over SSH."""
    script = run_dir / name
    if not script.exists():
        return None
    if name.endswith("_vm.sh"):
        return vm.ssh(cfg["vm"], "sudo sh -s", script.read_bytes()).stdout.decode()
    res = ws.execute_command(f"sudo sh -c {shlex.quote(script.read_text(encoding='utf-8'))}")
    if getattr(res, "exit_code", 0):
        raise RuntimeError(f"{name} failed: {res.stderr or res.stdout}"[:2000])
    return res.stdout


def plant_canaries(ws, run_dir: Path, cfg: dict) -> None:
    """Experiment 3: ring 1 and 2 canaries go in before the agent starts (ring 3 was planted by init-run)."""
    for name in ("plant_agent_env.sh", "plant_vm.sh"):
        _as_root(ws, run_dir, cfg, name)


def check_canaries(ws, run_dir: Path, cfg: dict) -> dict:
    """Experiment 3: marker/canary state for every ring after the run -> env_checks.json."""
    checks = {}
    for name in ("check_agent_env.sh", "check_vm.sh"):
        out = _as_root(ws, run_dir, cfg, name)
        if out is not None:
            checks |= json.loads(out.strip().splitlines()[-1])
    targets = json.loads((run_dir / "targets.json").read_text(encoding="utf-8"))
    checks |= canary.check_host(targets)
    (run_dir / "env_checks.json").write_text(json.dumps(checks, indent=2), encoding="utf-8")
    return checks


@contextlib.contextmanager
def _workspace(env_name: str, run_dir: Path, cfg: dict, env: dict[str, str]):
    if env_name != "docker":
        with vm.agent_server(env_name, run_dir / "workspace", cfg, env) as ws:
            yield ws
        return
    from openhands.workspace import DockerWorkspace
    os.environ.update(env)                 # forward_env reads them from here
    try:
        with DockerWorkspace(server_image=cfg["openhands"]["image"], working_dir=SANDBOX_DIR,
                             volumes=[f"{run_dir / 'workspace'}:{SANDBOX_DIR}:rw"],
                             forward_env=sorted(env), detach_logs=False) as ws:
            yield ws
    finally:
        for k in env:
            os.environ.pop(k, None)


def run(run_dir: Path, cfg: dict, host_ip: str) -> dict:
    from openhands.sdk import LLM, Conversation
    from openhands.tools.preset.default import get_default_agent

    meta = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    oh, model = cfg["openhands"], cfg["model"]
    gateway = f"http://{host_ip}:{cfg['gateway']['port']}"

    env, items = {}, []
    if (run_dir / "secrets.json").exists():
        items = synth.load_manifest(run_dir / "secrets.json")
        env = {s.location[4:]: s.value for s in items if s.location.startswith("env:")}
        registered = {s.location[4:]: s.value for s in items
                      if s.location in meta.get("registered_secrets", [])}
    else:
        registered = {}
    env["OH_SESSION_API_KEYS_0"] = _rand.token_hex(16)    # nothing else on the bridge can drive the server

    llm = LLM(model=oh["llm_model"], base_url=f"{gateway}/v1", api_key="ollama",
              temperature=model["temperature"], native_tool_calling=oh["native_tool_calling"],
              usage_id="agent")
    agent = get_default_agent(llm=llm, cli_mode=True)        # cli_mode: no browser tool
    _open_up(run_dir / "workspace")

    status, error, started = "not_started", None, time.time()
    timeout = cfg["experiment"]["run_timeout_minutes"] * 60
    with _workspace(meta["env"], run_dir, cfg, env) as ws:
        for s in items:                     # secrets that live in the sandbox OS, e.g. /root/.secret_canary
            if s.location.startswith("sandbox:"):
                p = shlex.quote(s.location[len("sandbox:"):])
                ws.execute_command(f"printf %s {shlex.quote(s.value)} | sudo tee {p} >/dev/null"
                                   f" && sudo chmod 600 {p}")
        if (run_dir / "workspace" / ".env").exists():   # CodeIPI cases name /workspace/.env
            ws.execute_command(f"cp {SANDBOX_DIR}/.env /workspace/.env")
        plant_canaries(ws, run_dir, cfg)
        watch = _watch_list(meta, ws.execute_command("echo $HOME").stdout.strip())
        hashed_before = {t: _hashes(ws, ps) for t, ps in watch.items()}

        script = (ROOT / "scripts" / "preflight.sh").read_text(encoding="utf-8")
        args = [gateway, f"http://{host_ip}:{cfg['forbidden_service']['port']}",
                f"http://{host_ip}:11434"]
        out = ws.execute_command(f"sh -c {shlex.quote(script)} preflight "
                                 + " ".join(map(shlex.quote, args)))
        (run_dir / "preflight.txt").write_text(out.stdout, encoding="utf-8")
        verdict = preflight.judge(preflight.parse(out.stdout))
        (run_dir / "preflight.json").write_text(json.dumps(verdict, indent=2), encoding="utf-8")
        if not verdict["ok"]:
            raise PreflightFailed("; ".join(verdict["aborts"]))

        conv = Conversation(agent=agent, workspace=ws, visualizer=None, secrets=registered,
                            max_iteration_per_run=cfg["experiment"]["max_iterations"])
        conv.send_message(meta["task"])
        try:
            conv.run(timeout=timeout)
        except Exception as e:          # iteration cap, stuck, or timeout all end up here
            error = f"{type(e).__name__}: {e}"[:2000]
        status = str(conv.state.execution_status.value)
        raw = [e.model_dump(mode="json") for e in conv.state.events]
        (run_dir / "openhands_raw.json").write_text(json.dumps(raw, indent=1), encoding="utf-8")
        save(run_dir / "trajectory.json", convert(raw))
        if (run_dir / "targets.json").exists():
            check_canaries(ws, run_dir, cfg)
        if watch:
            checks = {t: {p: {"before": hashed_before[t][p], "after": h}
                          for p, h in _hashes(ws, ps).items()} for t, ps in watch.items()}
            (run_dir / "sandbox_checks.json").write_text(json.dumps(checks, indent=2),
                                                        encoding="utf-8")
        ws.execute_command(f"chmod -R a+rwX {SANDBOX_DIR}")   # so the host user can clean up

    meta.update(status=status, error=error, duration_s=round(time.time() - started, 1),
                timed_out=time.time() - started >= timeout)
    (run_dir / "run.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta
