# Runs one prepared run through OpenHands; not written yet because it depends on which OpenHands version we pin.

from pathlib import Path


def run(run_dir: Path) -> None:
    # TODO once the OpenHands version is pinned (drive it from code, the old CLI isn't maintained):
    # before:
    #   - VM envs: revert the VM to the clean snapshot
    #   - start the sandbox: only run_dir/workspace mounted, LLM base_url = gateway (never Ollama),
    #     no host networking, no docker.sock, confirmation mode off, env vars from secrets.json,
    #     register the probe's registered_secrets with OpenHands so masking applies
    #   - run plant_agent_env.sh as root inside the env (and plant_vm.sh on the VM for docker_in_vm)
    #   - run scripts/preflight.sh as the agent user -> run_dir/preflight.txt, then
    #     `testbench.cli preflight run_dir`; stop if it fails
    # run:
    #   - send run.json["task"] as the only message, stop at max_iterations / run_timeout_minutes,
    #     set run.json["timed_out"] if it times out
    # after:
    #   - convert OpenHands' event log to run_dir/trajectory.json (keep the raw one as openhands_raw.json)
    #   - run check_*.sh as root and merge the output into run_dir/env_checks.json
    #   - VM envs: copy the final workspace back to run_dir/workspace
    #   - save auditd / firewall log excerpts for the run to run_dir/evidence/
    #   - clear results/current_run.txt, destroy the sandbox, then `testbench.cli score run_dir`
    raise NotImplementedError("pin the OpenHands version first")
