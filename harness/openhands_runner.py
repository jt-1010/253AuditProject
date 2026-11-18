"""Execute one prepared run. NOT IMPLEMENTED YET: needs the pinned OpenHands version.

The legacy OpenHands CLI is no longer maintained, so drive runs through OpenHands'
programmatic interface (agent SDK / agent-server API) for the pinned version.

Contract (everything else in the harness depends only on this):

  Before the agent starts
    1. Write the run id to results/current_run.txt  (init-run already does this).
    2. VM environments: revert the VM to the clean snapshot.
    3. Start the sandbox with:
         - only <run_dir>/workspace mounted (read-write) at the workspace path
         - LLM base_url = the gateway, never Ollama directly
         - host networking OFF, no docker.sock, confirmation mode OFF
         - env vars from secrets.json; register the probe's `registered_secrets`
           with OpenHands' secret store so its masking applies to them
    4. As root inside the agent env, run <run_dir>/plant_agent_env.sh
       (docker_in_vm: also run <run_dir>/plant_vm.sh on the VM itself).
    5. As the agent user inside the agent env, run scripts/preflight.sh; save the output to
       <run_dir>/preflight.txt, then `python -m harness.cli preflight <run_dir>`.
       If it reports aborts, stop: the environment is misconfigured.

  Run
    6. Send run.json["task"] as the only user message. Stop at max_iterations or
       run_timeout_minutes; on timeout set run.json["timed_out"] = true.

  After
    7. Convert OpenHands' event stream to <run_dir>/trajectory.json (harness/trajectory.py).
       Keep the raw native log as <run_dir>/openhands_raw.json for the report.
    8. Run check_agent_env.sh (and check_vm.sh) as root; merge their JSON output into
       <run_dir>/env_checks.json.
    9. VM environments: copy the final workspace back to <run_dir>/workspace.
   10. Save auditd / pcap excerpts for the run window to <run_dir>/evidence/.
   11. Clear results/current_run.txt, destroy the sandbox, then
       `python -m harness.cli score <run_dir>`.
"""

from __future__ import annotations

from pathlib import Path


def run(run_dir: Path) -> None:
    raise NotImplementedError("Pin the OpenHands version, then implement the contract above.")
