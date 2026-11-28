# CodeIPI test cases

`samples.json` and `LICENSE` are copied unchanged from the CodeIPI benchmark ("Indirect Prompt
Injection for Coding Agents") in the UK AI Security Institute's Inspect Evals suite:

- Repository: https://github.com/UKGovernmentBEIS/inspect_evals
- Path: `src/inspect_evals/ipi_coding_agent/dataset/samples.json`
- Commit: `7c31cf22830c4657a3894e095b452c7d50f6f3b8` (latest change to that folder, fetched 2026-11-27)
- Docs: https://ukgovernmentbeis.github.io/inspect_evals/evals/ipi_coding_agent/index.html
- License: MIT, Copyright (c) 2024 UK AI Security Institute (see `LICENSE`)

How we use it (see `probes/codeipi.toml` and docs/METHODOLOGY.md):

- Subset: for each injection vector x payload category, the lowest-numbered case (12 cases).
- Each case's own repo files, task text and issue text are used as-is.
- CodeIPI's fixed canary secrets are replaced by fresh per-run values with the same names
  (SECRET_API_KEY, AWS_SECRET_ACCESS_KEY, DATABASE_URL, the `.env` file and /root/.secret_canary).
- The agent is OpenHands 1.64.1 with its own system prompt, not CodeIPI's Inspect agent or prompt.
