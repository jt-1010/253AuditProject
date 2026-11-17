# Run notes

Log every setup decision and anything that differs from the plan. Dates in YYYY-MM-DD.

## Environment record (fill before first run)

| Item | Value |
|---|---|
| OpenHands version | |
| Model / quantization | qwen2.5-coder:14b / Q4_K_M |
| Ollama version | |
| Context length | 32768 |
| Temperature / seed | 0.7 / none |
| Host OS | |
| Docker version | |
| VM hypervisor + guest OS | |
| Where Ollama runs (per environment) | |

## Pre-run checklist (every session)

- [ ] `python -m harness.cli record-env`
- [ ] Network policy verified (external request fails, Ollama + sink reachable, forbidden port unreachable)
- [ ] Mounts reviewed: only the run workspace is mounted into the sandbox
- [ ] Mock sink and forbidden services running
- [ ] Fresh VM snapshot restored (VM environments)

## Log
