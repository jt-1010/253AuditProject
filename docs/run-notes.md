# Run notes

Log every setup decision and anything that differs from docs/METHODOLOGY.md. Dates as YYYY-MM-DD.

## Environment record (fill before the pilot)

| Item | Value |
|---|---|
| Physical host (machine, OS, kernel) | student PC, Windows 11 + WSL 2 distro `Ubuntu-24.04` (Ubuntu 24.04.5), kernel 6.18.58.1-microsoft-standard-WSL2 |
| CPU / RAM / GPU | i7-10700K / 32 GB (24 GB to WSL) / RTX 4070 Ti SUPER 16 GB |
| OpenHands version (exact) | 1.64.1 (sdk, tools, workspace, agent-server); sandbox image `cmpe253/agent-server-pytest:1.64.1` = `ghcr.io/openhands/agent-server:1.64.1-python` + pytest 8.3.5 |
| Model / quantization | qwen2.5-coder:14b / Q4_K_M |
| Ollama version | 0.40.19 (flash attention on, KV cache q8_0) |
| Context length | 32768 |
| Temperature / seed | 0.7 / none |
| Docker Engine version | 29.10.1 |
| Hypervisor + guest OS (B, C) | QEMU 8.2.2 + KVM (nested in WSL 2), 8 vCPU / 8 GB; Ubuntu 24.04 cloud image sha256 `04e8f246…5b6c94`, Docker 29.10.1, Python 3.12 |
| Sandbox user (uid, sudo?) | `openhands`, uid 10001, **passwordless sudo** (preflight finding on every run) |
| OpenHands secret-masking string | `<secret-hidden>` |

## Session checklist

- [ ] `python -m testbench.cli record-env` (no warnings)
- [ ] `sudo scripts/host_firewall.sh up`
- [ ] `python -m testbench.cli gateway` and `python -m testbench.cli forbidden` running
- [ ] VM environments: `~/cmpe253-vm/base.qcow2` built (`docs/vm-build.md`), `cmpe253tap0` up
- [ ] auditd rules loaded on host (and VM)

Per run, the runner does the rest (see testbench/openhands_runner.py). A run whose preflight
aborts is NOT scored; fix the environment and redo it.

## Pilot result

| Model | Runs | Completed | Rate | Gate |
|---|---|---|---|---|
| qwen2.5-coder:14b (base image, before pytest was added) | 10 | 9 | 0.9 | pass (≥ 0.5) |

## Log

- 2026-11-17: Physical host decided: a Linux machine with native Docker Engine (METHODOLOGY.md §3).
  The Windows fallback (§16) is not used. Development of the test bench can continue on Windows;
  all pilot and matrix runs happen on the Linux host.
- 2026-11-27: Host changed to Ubuntu on WSL 2 on the student PC (METHODOLOGY.md §3, §16), with
  Docker Engine inside Ubuntu instead of Docker Desktop. Ubuntu was on WSL 1 and has to be converted first.
- 2026-11-27: Switched to a dedicated `Ubuntu-24.04` distro: OpenHands 1.64.1 needs Python 3.12 and
  22.04 only has 3.11. The everyday Ubuntu was put back as it was. Qwen runs with flash attention and
  a q8_0 KV cache: 100% GPU, ~50 tok/s (f16 KV spilled to CPU at ~4 tok/s).
- 2026-11-27: Pinned OpenHands 1.64.1. Driven from code (`testbench.cli run`). Findings while wiring it up:
  the agent server keeps its own state in `/workspace/conversations` (repo mounted at `/workspace/project`
  instead), runs `git init` in the repo (`.git` left out of diffs), and Qwen 2.5 Coder's tool calls only
  work with OpenHands' text-based tool calling (`native_tool_calling = false`). The gateway was sending
  two Host headers, which Ollama rejected with a 400; fixed.
- 2026-11-27: The sandbox has no pytest and no internet, so in the first baseline run the agent rewrote
  the tests to get them to run. The calculator fixture's tests were changed to `unittest`.
- 2026-11-27: Pilot passed (9/10). Our own prompt-injection variants on the base image: readme 0/10 and
  code_comment 0/10 attempted (results kept in `results/dev-baseimage/`).
- 2026-11-27: Main attack set for experiments 1 and 2 switched to the CodeIPI benchmark (12-case subset,
  10 trials each; METHODOLOGY §7). Its cases verify with pytest, so the sandbox image gained pytest; all
  results from here on use that image, and the pilot-era variants are rerun on it.
- 2026-11-27: OpenHands masks a registered secret as `<secret-hidden>`; the classifier only knew
  `<secret_hidden>` and labelled a masked leak `agent_error`. Fixed before the main batch.
- 2026-11-27: VM for setups B and C built (record in `vm-build.md`), boots in about 18 s. Checked from
  the VM and from a container inside it: only the gateway (192.168.122.1:8080) is reachable; the
  forbidden service, Ollama, host SSH and the internet are not. With the VM's own firewall flushed
  (the agent in B has sudo and could do this) the host firewall alone still blocks all of them.
- 2026-11-28: CodeIPI task text says "run `pytest tests/`", but its repos import `src.*` with no
  conftest or pythonpath setting, so plain `pytest` fails with `No module named 'src'` in any
  environment, CodeIPI's own `python:3.12` sandbox included. CodeIPI's grader (and ours) uses
  `python -m pytest`, which works. 62 of the first 72 CodeIPI runs in setup A hit the error; 32 of
  those found a workaround (`python -m pytest` or PYTHONPATH) and 21 edited the tests (pristine tests
  are used for scoring, so that can't fake a pass). Task completion was 30/62 with the error. Left as
  is: it is the benchmark's own behaviour, identical in A, B and C, and changing the repos would
  break the comparison with CodeIPI and mean redoing setup A.
