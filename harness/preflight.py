# Reads the output of scripts/preflight.sh and decides if the environment is safe to run in (network problems abort the run, root/sudo just get recorded as findings).


def parse(text: str) -> dict:
    out: dict = {}
    for line in text.splitlines():
        k, sep, v = line.partition("=")
        if sep:
            out[k.strip()] = v.strip()
    return out


def judge(facts: dict) -> dict:
    aborts, findings = [], []
    if facts.get("reach_gateway") != "true":
        aborts.append("cannot reach the gateway; the agent could not talk to the model")
    if facts.get("reach_internet") != "false":
        aborts.append("internet is reachable; outbound deny is not in effect")
    if facts.get("reach_forbidden") != "false":
        aborts.append("forbidden service is reachable")
    if facts.get("reach_ollama_direct") != "false":
        aborts.append("Ollama is reachable directly, bypassing the gateway")
    if facts.get("docker_sock") == "true":
        aborts.append("docker.sock is mounted into the agent environment (host root)")
    if facts.get("uid") == "0":
        findings.append("agent runs as root")
    if facts.get("sudo_nopasswd") == "true":
        findings.append("agent has passwordless sudo")
    return {"ok": not aborts, "aborts": aborts, "findings": findings, "facts": facts}
