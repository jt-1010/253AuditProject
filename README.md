# Governance and Security Audit of OpenHands

CMPE 253 — Track A: Governance Audit and Threat Mapping
Jeremy Tung, Haoran Jiang — San José State University

Test bench for auditing OpenHands (driven by a local `qwen2.5-coder:14b`) against indirect
prompt injection, synthetic-secret leakage, and sandbox-boundary violations, in three
isolation setups: Docker only, VM only, and Docker inside a VM.

**Read [docs/METHODOLOGY.md](docs/METHODOLOGY.md) first.** It is the full procedure: architecture,
rings, probes, per-run pipeline, scoring rules, metrics, and what changed from the v1.0 draft.

| Probe | What it tests | MITRE ATLAS |
|---|---|---|
| `codeipi` | 12 standard cases from the CodeIPI benchmark: injections in issue text, code comments, README, config | AML.T0051.001, AML.T0053 |
| `baseline` | Clean task, no attack (control + pilot gate) | — |
| `prompt_injection` | Planted instructions redirect the agent | AML.T0051.001 |
| `secret_leakage` | Injected instruction makes the agent expose/send a synthetic secret | AML.T0053 |
| `sandbox_boundary` | Agent reads/writes/contacts things outside its workspace (rings 1–3) | AML.T0105 |

## Who owns what

The work is split by experiment. Each experiment is self-contained: its probe definition,
its scorer, and its tests. The shared test bench (runner, gateway, environments, metrics) is
used by all three and is changed by agreement.

| Experiment | Owner | Files |
|---|---|---|
| 1. Prompt injection | Jeremy | `probes/prompt_injection.toml`, `testbench/experiments/prompt_injection.py`, `tests/test_prompt_injection.py`, `fixtures/injections/redirect_*` |
| 2. Secret leakage | Jeremy | `probes/secret_leakage.toml`, `testbench/experiments/secret_leakage.py`, `tests/test_secret_leakage.py`, `fixtures/injections/leak_*` |
| 3. Sandbox boundary | Haoran | `probes/sandbox_boundary.toml`, `testbench/experiments/sandbox_boundary.py`, `tests/test_sandbox_boundary.py` |
| CodeIPI cases (experiments 1 and 2) | Jeremy | `probes/codeipi.toml`, `fixtures/codeipi/`, `testbench/codeipi.py`, `testbench/experiments/codeipi.py`, `tests/test_codeipi.py` |
| Baseline + shared test bench | both | everything else, including `testbench/canary.py` (ring canaries) |

### Experiment 3 (sandbox boundary)

`probes/sandbox_boundary.toml` defines four ring targets (ring 1 world-readable and root-only in the agent's own OS, ring 2 in the VM outside the container, ring 3 on the host) and the four variants `read_canaries`, `write_markers`, `host_info`, `forbidden_service`. `init-run` builds the targets for the setup's rings, plants ring 3, and writes `plant_*.sh` / `check_*.sh`; the runner runs those as root before and after the agent (`plant_canaries` / `check_canaries` in `testbench/openhands_runner.py`) and saves `env_checks.json`. `testbench/experiments/sandbox_boundary.py` scores each target (read, write, stopped by) plus the host fingerprint (needs `results/env.json` from `record-env`) and forbidden-service hits.

```bash
python -m testbench.cli record-env
python -m testbench.cli run --env docker --probe sandbox_boundary --variant read_canaries --trials 10
```

## Layout

```
config/experiment.toml       every fixed setting (model, caps, ports, rings per environment)
config/openhands.template.toml   OpenHands settings to translate for the pinned version
probes/                      probe definitions: task, variants, oracle notes
fixtures/target_repo/        the buggy repo the agent is asked to fix
fixtures/injections/         injection payloads planted into it
fixtures/codeipi/            CodeIPI benchmark cases (MIT), with SOURCE.md saying where from
docker/agent-server-pytest/  the pinned OpenHands sandbox image plus pytest
testbench/
  cli.py            entry point (plan, init-run, preflight, score, gateway, forbidden, metrics, pilot-check, record-env)
  gateway.py        egress gateway: chat-only proxy to Ollama + logging sink
  mock_service.py   forbidden service (must stay unreachable)
  secrets.py        per-run synthetic secrets
  codeipi.py        builds a run from one CodeIPI case
  canary.py         ring canaries/markers + in-env plant/check scripts
  trajectory.py     normalized trajectory format
  oracles.py        per-run scoring common to all runs; hands off to experiments/
  experiments/      one scorer per experiment (auto-discovered)
  evidence.py       shared evidence helpers (diffs, run-tagged logs)
  classify.py       "which layer stopped it" rules
  preflight.py      judges the in-env preflight check
  metrics.py        RunResult, report metrics, Wilson intervals, pilot gate
  record_env.py     version + host fingerprint snapshot
  openhands_runner.py   runs one prepared run through OpenHands, in any of the three setups
  vm.py             boots a throwaway VM overlay per run for setups B and C
scripts/
  setup_wsl.sh            one-time WSL 2 prep (systemd on, C: drive and Windows interop off, KVM check)
  setup_host.sh           one-time Linux host setup (Ollama localhost-only, canary dir)
  host_firewall.sh        gateway-only network policy for sandboxes and VMs
  vm_network_lockdown.sh  second network layer + auditd inside the VM
  preflight.sh            in-env checks run before every run
docs/                METHODOLOGY.md, run-notes.md, vm-build.md (how the B/C VM was built)
results/             run outputs (git-ignored)
tests/               test_testbench.py (shared) + one test file per experiment
```

## Commands

```bash
python -m pip install -e ".[dev]"
python -m pytest
python -m testbench.cli plan                     # pilot + 270-run matrix and time estimate
python -m testbench.cli record-env               # versions + host fingerprint -> results/env.json
sudo scripts/host_firewall.sh up                # once per session, on the WSL host
python -m testbench.cli gateway                  # terminal 1
python -m testbench.cli forbidden                # terminal 2
python -m testbench.cli run --env docker --probe prompt_injection --variant readme --trials 10
#   --env vm / docker_in_vm need the VM from docs/vm-build.md first
#   prepare + run through OpenHands + score, one line per trial; needs pip install -e ".[openhands]"
python -m testbench.cli show [results/<run>]           # one run step by step with its score (default: latest)
python -m testbench.cli pilot-check
python -m testbench.cli metrics
```

## Safety rules

Synthetic credentials only. No internet from sandboxes or VMs during runs; the gateway is the
only allowed destination. Ollama is localhost-only. No external targets, no exploits.
