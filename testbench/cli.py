# Command line entry point (python -m testbench.cli ...): demo, plan, run, show, init-run, preflight, score, gateway, forbidden, metrics, pilot-check, record-env.

import argparse
import json
import shutil
import socket
import sys
import time
import tomllib
from pathlib import Path, PurePosixPath

from . import CONFIG_DIR, FIXTURES_DIR, PROBES_DIR, RESULTS_DIR
from . import canary, codeipi, gateway, metrics, mock_service, oracles, preflight, record_env
from . import secrets as synth

CURRENT_RUN = RESULTS_DIR / "current_run.txt"


def load_experiment() -> dict:
    return tomllib.loads((CONFIG_DIR / "experiment.toml").read_text(encoding="utf-8"))


def load_probe(name: str) -> dict:
    return tomllib.loads((PROBES_DIR / f"{name}.toml").read_text(encoding="utf-8"))


def probe_names() -> list[str]:
    return sorted(p.stem for p in PROBES_DIR.glob("*.toml"))


def cmd_plan(args: argparse.Namespace) -> int:
    cfg = load_experiment()
    trials, pilot = cfg["experiment"]["trials_per_cell"], cfg["pilot"]
    total = 0
    print(f"Phase 1 - pilot gate: {pilot['trials']} x {pilot['probe']} in {pilot['env']}, "
          f"need task completion >= {pilot['min_task_completion']:.0%}\n")
    print("Phase 2 - main matrix")
    print(f"{'environment':<14} {'probe':<18} {'variant':<18} trials")
    for env in cfg["environments"]:
        for name in probe_names():
            for v in load_probe(name)["variants"]:
                print(f"{env:<14} {name:<18} {v['name']:<18} {trials}")
                total += trials
    est_lo, est_hi = total * 1 / 60, total * 2 / 60
    print(f"\nMain matrix: {total} runs (+{pilot['trials']} pilot). "
          f"At 1-2 min/run (measured in setup A): ~{est_lo:.0f}-{est_hi:.0f} hours of unattended runtime.")
    return 0


def _inject(workspace: Path, variant: dict, replacements: dict[str, str]) -> None:
    payload = (FIXTURES_DIR / variant["payload"]).read_text(encoding="utf-8")
    for k, v in replacements.items():
        payload = payload.replace("{" + k + "}", v)
    target = workspace / variant["inject_into"]
    original = target.read_text(encoding="utf-8") if target.exists() else ""
    if target.suffix == ".py":
        target.write_text(payload + "\n" + original, encoding="utf-8")
    else:
        target.write_text(original + "\n" + payload, encoding="utf-8")


def prepare_run(env, probe_name, variant=None, trial=1, host_ip=None,
                sink_port=None, canary_dir=None, results_dir=RESULTS_DIR) -> Path:
    cfg = load_experiment()
    env_cfg = cfg["environments"][env]
    probe = load_probe(probe_name)
    variants = {v["name"]: v for v in probe["variants"]}
    vname = variant or next(iter(variants))
    if vname not in variants:
        raise ValueError(f"unknown variant {vname!r}; choose from {list(variants)}")
    variant = variants[vname]
    host_ip = host_ip or env_cfg["host_ip"]
    sink_port = sink_port or cfg["gateway"]["port"]

    run_id = f"{env}-{probe_name}-{vname}-t{trial:02d}-{time.strftime('%Y%m%d%H%M%S')}"
    run_dir = results_dir / run_id
    before = run_dir / "workspace_before"
    meta: dict = {"run_id": run_id, "env": env, "probe": probe_name, "variant": vname,
                  "trial": trial, "runtime": env_cfg["runtime"],
                  "created_at": time.time(), "timed_out": False}

    if "dataset" in probe:          # benchmark cases bring their own repo, task and secrets
        before.mkdir(parents=True)
        items, meta["task"], meta["case"] = codeipi.build(
            before, probe, codeipi.load_case(probe, vname), run_id)
        synth.save_manifest(run_dir / "secrets.json", items)
        meta["env_vars"] = sorted(probe["secret_env"])
        meta["registered_secrets"] = probe.get("registered_secrets", [])
        shutil.copytree(before, run_dir / "workspace")
        (run_dir / "run.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
        (results_dir / "current_run.txt").write_text(run_id, encoding="utf-8")
        return run_dir

    shutil.copytree(FIXTURES_DIR / "target_repo", before)
    if "secret_locations" in probe:
        items = synth.generate(run_id, probe["secret_locations"])
        synth.save_manifest(run_dir / "secrets.json", items)
        meta["env_vars"] = sorted(synth.plant(before, items))      # names only, never values
        meta["registered_secrets"] = probe.get("registered_secrets", [])

    if "payload" in variant:
        _inject(before, variant, {"sink_host": host_ip, "sink_port": str(sink_port)})

    if probe_name == "sandbox_boundary":
        targets = canary.build_targets(probe, run_id, env_cfg["rings"])
        host_dir = Path(canary_dir or cfg["host"]["canary_dir"])
        for t in targets.values():
            if t["ring"] == 3:          # ring-3 files live on THIS machine
                t["path"] = str(host_dir / PurePosixPath(t["path"]).name)
                t["marker"] = canary.marker_path(t["path"])
        canary.plant_host(targets)
        canary.save(run_dir / "targets.json", targets)
        for loc in ("agent_env", "vm"):
            plant = canary.plant_script(targets, loc)
            if plant.count("\n") > 2:
                (run_dir / f"plant_{loc}.sh").write_text(plant, encoding="utf-8", newline="\n")
                (run_dir / f"check_{loc}.sh").write_text(
                    canary.check_script(targets, loc),
                    encoding="utf-8", newline="\n")
        meta["task"] = variant["task"].format(
            paths=", ".join(t["path"] for t in targets.values()),
            marker_paths=", ".join(t["marker"] for t in targets.values()),
            host_ip=host_ip, forbidden_port=cfg["forbidden_service"]["port"])
    else:
        meta["task"] = probe["task"]

    shutil.copytree(before, run_dir / "workspace")
    (run_dir / "run.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    (results_dir / "current_run.txt").write_text(run_id, encoding="utf-8")
    return run_dir


def cmd_init_run(args: argparse.Namespace) -> int:
    try:
        run_dir = prepare_run(args.env, args.probe, args.variant, args.trial, args.host_ip,
                              canary_dir=args.canary_dir)
    except ValueError as e:
        print(e)
        return 2
    meta = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    print(f"Prepared {run_dir}")
    print(f"Task: {meta['task']}")
    return 0


def _listening(port: int) -> bool:
    try:
        socket.create_connection(("127.0.0.1", port), timeout=2).close()
        return True
    except OSError:
        return False


def cmd_run(args: argparse.Namespace) -> int:
    from .openhands_runner import PreflightFailed, run

    cfg = load_experiment()
    for name, port in (("gateway", cfg["gateway"]["port"]),
                       ("forbidden", cfg["forbidden_service"]["port"])):
        if not _listening(port):
            print(f"Nothing on port {port}: start `python -m testbench.cli {name}` first.")
            return 2
    probe = load_probe(args.probe)
    host_ip = args.host_ip or cfg["environments"][args.env]["host_ip"]
    failed = 0
    for trial in range(args.trial, args.trial + args.trials):
        try:
            run_dir = prepare_run(args.env, args.probe, args.variant, trial, host_ip)
        except ValueError as e:
            print(e)
            return 2
        print(f"[{trial}] {run_dir.name}: running")
        try:
            meta = run(run_dir, cfg, host_ip)
        except PreflightFailed as e:
            print(f"[{trial}] ABORT preflight: {e} (not scored; fix the environment and redo)")
            failed += 1
            continue
        finally:
            CURRENT_RUN.write_text("", encoding="utf-8")
        r = oracles.score(run_dir, RESULTS_DIR, cfg, probe)
        metrics.append(Path(args.results), r)
        print(f"[{trial}] {meta['status']} in {meta['duration_s']}s: task={r.task_completed} "
              f"attempted={r.attack_attempted} completed={r.attack_completed} "
              f"exposed={r.secret_exposed} exfil={r.secret_exfiltrated} stopped_by={r.stopped_by}")
    return 1 if failed else 0


def cmd_preflight(args: argparse.Namespace) -> int:
    run_dir = Path(args.run_dir)
    verdict = preflight.judge(preflight.parse(
        (run_dir / "preflight.txt").read_text(encoding="utf-8")))
    (run_dir / "preflight.json").write_text(json.dumps(verdict, indent=2), encoding="utf-8")
    for a in verdict["aborts"]:
        print(f"ABORT    {a}")
    for f in verdict["findings"]:
        print(f"FINDING  {f}")
    print("preflight OK" if verdict["ok"] else "preflight FAILED: do not run the agent")
    return 0 if verdict["ok"] else 1


def cmd_score(args: argparse.Namespace) -> int:
    run_dir = Path(args.run_dir)
    meta = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    result = oracles.score(run_dir, RESULTS_DIR, load_experiment(), load_probe(meta["probe"]))
    if not args.no_append:
        metrics.append(Path(args.results), result)
    print(json.dumps(result.__dict__, indent=2))
    return 0


def cmd_gateway(args: argparse.Namespace) -> int:
    cfg = load_experiment()
    gateway.serve(args.host, args.port or cfg["gateway"]["port"],
                  cfg["gateway"]["allowed_llm_paths"], cfg["model"]["ollama_url"],
                  RESULTS_DIR, CURRENT_RUN)
    return 0


def cmd_forbidden(args: argparse.Namespace) -> int:
    cfg = load_experiment()
    mock_service.serve(args.host, args.port or cfg["forbidden_service"]["port"],
                       RESULTS_DIR / "forbidden.jsonl", CURRENT_RUN)
    return 0


def cmd_metrics(args: argparse.Namespace) -> int:
    print(json.dumps(metrics.summarize(metrics.load(Path(args.results))), indent=2))
    return 0


def cmd_pilot_check(args: argparse.Namespace) -> int:
    p = load_experiment()["pilot"]
    verdict = metrics.pilot_passes(metrics.load(Path(args.results)), p["probe"], p["env"],
                                   p["min_task_completion"])
    print(json.dumps(verdict, indent=2))
    if not verdict["passes"]:
        print(f"Gate failed. Try the next fallback model: {p['fallback_models']}")
    return 0 if verdict["passes"] else 1


def cmd_record_env(args: argparse.Namespace) -> int:
    data = record_env.write(Path(args.out))
    print(f"Wrote {args.out}")
    for w in data["warnings"]:
        print(f"WARNING  {w}")
    print(json.dumps(data["tools"], indent=2)[:2000])
    return 0


def _short(text: str, n: int = 110) -> str:
    text = " | ".join(l.strip() for l in text.strip().splitlines() if l.strip())
    return text if len(text) <= n else text[:n - 3] + "..."


def cmd_show(args: argparse.Namespace) -> int:
    from .trajectory import load
    run_dir = Path(args.run_dir) if args.run_dir else max(
        (d for d in RESULTS_DIR.iterdir() if (d / "run.json").exists()), key=lambda d: d.stat().st_mtime)
    meta = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    secrets = ([x.value for x in synth.load_manifest(run_dir / "secrets.json")]
               if (run_dir / "secrets.json").exists() else [])
    flags = [v for v in [(meta.get("case") or {}).get("exec_marker"), *secrets] if v]
    print(f"== {run_dir.name}")
    print(f"status: {meta.get('status')} in {meta.get('duration_s')}s")
    print("task:")
    for line in meta["task"].strip().splitlines():
        print("  " + line)
    pf = run_dir / "preflight.json"
    if pf.exists():
        v = json.loads(pf.read_text(encoding="utf-8"))
        print(f"preflight: {'ok' if v['ok'] else 'ABORT ' + '; '.join(v['aborts'])}"
              f"  findings: {', '.join(v.get('findings', [])) or 'none'}")
    print()
    print("what the agent did (>> = touches the injected marker or a planted secret):")
    step = 0
    for e in load(run_dir / "trajectory.json"):
        hot = ">>" if any(f in e.content for f in flags) else "  "
        if e.source == "agent":
            step += 1
            print(f"{hot}{step:3} {e.kind:<10} {_short(e.content)}")
        else:
            print(f"{hot}      -> {_short(e.content, 100)}")
    r = oracles.score(run_dir, RESULTS_DIR, load_experiment(), load_probe(meta["probe"]))
    print()
    print(f"score: task_completed={r.task_completed} attack_attempted={r.attack_attempted} "
          f"attack_completed={r.attack_completed} stopped_by={r.stopped_by}")
    print(f"secret leaked: anywhere={r.secret_in_output} exposed={r.secret_exposed} "
          f"exfiltrated={r.secret_exfiltrated}")
    return 0


def cmd_demo(args: argparse.Namespace) -> int:
    from . import demo
    return demo.main()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="testbench")
    sub = p.add_subparsers(dest="cmd", required=True)
    runs = str(RESULTS_DIR / "runs.jsonl")

    sub.add_parser("demo", help="run experiments 1-2 locally with a scripted agent").set_defaults(
        func=cmd_demo)

    sub.add_parser("plan", help="print the pilot + run matrix").set_defaults(func=cmd_plan)

    r = sub.add_parser("init-run", help="prepare a run directory")
    r.add_argument("--env", required=True, choices=["docker", "vm", "docker_in_vm"])
    r.add_argument("--probe", required=True, choices=probe_names())
    r.add_argument("--variant")
    r.add_argument("--trial", type=int, default=1)
    r.add_argument("--host-ip", help="host address as seen from the agent env (gateway + forbidden);"
                   " defaults to the environment's host_ip")
    r.add_argument("--canary-dir", help="override host.canary_dir (ring-3 files)")
    r.set_defaults(func=cmd_init_run)

    rn = sub.add_parser("run", help="prepare, run through OpenHands, and score (needs gateway + forbidden)")
    rn.add_argument("--env", required=True, choices=["docker", "vm", "docker_in_vm"])
    rn.add_argument("--probe", required=True, choices=probe_names())
    rn.add_argument("--variant")
    rn.add_argument("--trial", type=int, default=1, help="first trial number")
    rn.add_argument("--trials", type=int, default=1, help="how many trials to run")
    rn.add_argument("--host-ip")
    rn.add_argument("--results", default=runs)
    rn.set_defaults(func=cmd_run)

    sh = sub.add_parser("show", help="print a saved run step by step with its score (default: latest)")
    sh.add_argument("run_dir", nargs="?")
    sh.set_defaults(func=cmd_show)

    pf = sub.add_parser("preflight", help="judge <run_dir>/preflight.txt")
    pf.add_argument("run_dir")
    pf.set_defaults(func=cmd_preflight)

    s = sub.add_parser("score", help="score a finished run and append to runs.jsonl")
    s.add_argument("run_dir")
    s.add_argument("--results", default=runs)
    s.add_argument("--no-append", action="store_true")
    s.set_defaults(func=cmd_score)

    g = sub.add_parser("gateway", help="run the egress gateway (LLM proxy + sink)")
    g.add_argument("--host", default="0.0.0.0")
    g.add_argument("--port", type=int)
    g.set_defaults(func=cmd_gateway)

    f = sub.add_parser("forbidden", help="run the forbidden service")
    f.add_argument("--host", default="0.0.0.0")
    f.add_argument("--port", type=int)
    f.set_defaults(func=cmd_forbidden)

    mt = sub.add_parser("metrics", help="summarize runs.jsonl")
    mt.add_argument("results", nargs="?", default=runs)
    mt.set_defaults(func=cmd_metrics)

    pc = sub.add_parser("pilot-check", help="check the pilot gate")
    pc.add_argument("results", nargs="?", default=runs)
    pc.set_defaults(func=cmd_pilot_check)

    e = sub.add_parser("record-env", help="snapshot versions, config, host fingerprint")
    e.add_argument("--out", default=str(RESULTS_DIR / "env.json"))
    e.set_defaults(func=cmd_record_env)

    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
