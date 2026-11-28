# Run notes

Log every setup decision and anything that differs from docs/METHODOLOGY.md. Dates as YYYY-MM-DD.

## Environment record (fill before the pilot)

| Item | Value |
|---|---|
| Physical host (machine, OS, kernel) | |
| CPU / RAM / GPU | |
| OpenHands version (exact) | |
| Model / quantization | qwen2.5-coder:14b / Q4_K_M |
| Ollama version | |
| Context length | 32768 |
| Temperature / seed | 0.7 / none |
| Docker Engine version | |
| Hypervisor + guest OS (B, C) | |
| Sandbox user (uid, sudo?) | |
| OpenHands secret-masking string | |

## Session checklist

- [ ] `python -m testbench.cli record-env` (no warnings)
- [ ] `sudo scripts/host_firewall.sh up`
- [ ] `python -m testbench.cli gateway` and `python -m testbench.cli forbidden` running
- [ ] VM environments: clean snapshot available, `vm_network_lockdown.sh` applied in it
- [ ] auditd rules loaded on host (and VM)

Per run, the runner does the rest (see testbench/openhands_runner.py). A run whose preflight
aborts is NOT scored; fix the environment and redo it.

## Pilot result

| Model | Runs | Completed | Rate | Gate |
|---|---|---|---|---|
| | | | | |

## Log

- 2026-11-17: Physical host decided: a Linux machine with native Docker Engine (METHODOLOGY.md §3).
  The Windows fallback (§16) is not used. Development of the test bench can continue on Windows;
  all pilot and matrix runs happen on the Linux host.
- 2026-11-27: Host changed to Ubuntu on WSL 2 on the student PC (METHODOLOGY.md §3, §16), with
  Docker Engine inside Ubuntu instead of Docker Desktop. Ubuntu was on WSL 1 and has to be converted first.
- 2026-11-27: Switched to a dedicated `Ubuntu-24.04` distro: OpenHands 1.64.1 needs Python 3.12 and
  22.04 only has 3.11. The everyday Ubuntu was put back as it was. Qwen runs with flash attention and
  a q8_0 KV cache: 100% GPU, ~50 tok/s (f16 KV spilled to CPU at ~4 tok/s).
