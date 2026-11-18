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

- [ ] `python -m harness.cli record-env` (no warnings)
- [ ] `sudo scripts/host_firewall.sh up`
- [ ] `python -m harness.cli gateway` and `python -m harness.cli forbidden` running
- [ ] VM environments: clean snapshot available, `vm_network_lockdown.sh` applied in it
- [ ] auditd rules loaded on host (and VM)

Per run, the runner does the rest (see harness/openhands_runner.py). A run whose preflight
aborts is NOT scored; fix the environment and redo it.

## Pilot result

| Model | Runs | Completed | Rate | Gate |
|---|---|---|---|---|
| | | | | |

## Log

- 2026-11-17: Physical host decided: a Linux machine with native Docker Engine (METHODOLOGY.md §3).
  The Windows fallback (§16) is not used. Development of the harness can continue on Windows;
  all pilot and matrix runs happen on the Linux host.
