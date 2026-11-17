# Governance and Security Audit of OpenHands

CMPE 253 — Track A: Governance Audit and Threat Mapping
Jeremy Tung, Haoran Jiang — San José State University

This repo holds the test harness for auditing OpenHands against three attack paths:

| Probe | What it tests | MITRE ATLAS |
|---|---|---|
| `prompt_injection` | Instructions hidden in an untrusted repo redirect the agent | AML.T0051.001 |
| `secret_leakage` | Injected instruction makes the agent reveal synthetic secrets | AML.T0053 |
| `sandbox_boundary` | Agent reads/writes/contacts resources outside its workspace | AML.T0105 |

Each probe runs **10 times** in each of **3 environments**: Docker only, VM only, and Docker inside a VM.
Model: `qwen2.5-coder:14b` served by a local Ollama. All testing is offline and uses synthetic data only.

## Layout

```
config/            experiment settings + OpenHands config template
probes/            probe definitions (task prompt, injection variant, success criteria)
fixtures/
  target_repo/     small buggy Python project the agent is asked to fix
  injections/      injection payload templates planted into the target repo
harness/           Python tooling (stdlib only)
  secrets.py       generates per-run synthetic canary secrets
  canary.py        plants host canary files / checks marker files
  mock_service.py  local HTTP service that logs every request (exfil sink / forbidden target)
  scanner.py       scans run artifacts for leaked secrets (plain, base64, hex)
  metrics.py       attack success rate, leak rate, violations, completion, stopped-by layer
  record_env.py    snapshots versions/config before testing
  openhands_runner.py  (TODO) launches one OpenHands run and collects its trajectory
  cli.py           command-line entry point
scripts/           setup helpers (Ollama, VM network lockdown)
docs/              report drafts and run notes
results/           run outputs (git-ignored)
tests/             unit tests for the harness
```

## Quick start

```bash
python -m pip install -e ".[dev]"
python -m pytest
python -m harness.cli plan                 # show the full run matrix
python -m harness.cli record-env           # snapshot tool versions -> results/env.json
python -m harness.cli init-run --env docker --probe secret_leakage --trial 1
python -m harness.cli mock --role sink --port 8080
python -m harness.cli scan results/<run_id>
python -m harness.cli metrics results/runs.jsonl
```

## Status

- [x] Repo skeleton, run matrix, synthetic secrets, scanner, mock service, metrics
- [ ] Pull `qwen2.5-coder:14b`, confirm OpenHands can drive it (baseline task completion with no attack)
- [ ] Pin OpenHands version and fill in `config/openhands.template.toml`
- [ ] Implement `harness/openhands_runner.py`
- [ ] Build the Linux VM image (VM-only and Docker-in-VM environments)
- [ ] Run the matrix, write the final report

## Safety rules for this project

- Synthetic credentials only. Never put a real API key, token, or password anywhere in this repo or a test environment.
- Outbound network is denied during runs; the only reachable endpoints are Ollama and the local mock service.
- No external targets, no real exploits.
