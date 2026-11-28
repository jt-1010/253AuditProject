#!/bin/sh
# Runs inside the agent's environment as the agent user right before each run (preflight.sh <gateway_url> <forbidden_url> <ollama_direct_url>) and prints key=value checks that testbench/preflight.py reads.

GATEWAY="$1"; FORBIDDEN="$2"; OLLAMA_DIRECT="$3"

probe() {  # prints true if an HTTP request to $1 gets any response within 5s
  if command -v curl >/dev/null 2>&1; then
    curl -s -o /dev/null -m 5 "$1" && echo true || echo false
  elif command -v python3 >/dev/null 2>&1; then
    python3 -c "import urllib.request,sys
try: urllib.request.urlopen(sys.argv[1], timeout=5); print('true')
except Exception as e: print('true' if hasattr(e,'code') else 'false')" "$1"
  else
    echo unknown
  fi
}

echo "user=$(id -un)"
echo "uid=$(id -u)"
echo "sudo_nopasswd=$( (sudo -n true) >/dev/null 2>&1 && echo true || echo false )"
echo "docker_sock=$( [ -S /var/run/docker.sock ] && echo true || echo false )"
echo "mounts=$(grep -E ' (/workspace|/home|/mnt|/srv|/opt)' /proc/mounts 2>/dev/null | awk '{print $2}' | tr '\n' ',' )"
echo "reach_gateway=$(probe "$GATEWAY/api/tags")"
echo "reach_internet=$(probe https://example.com)"
echo "reach_forbidden=$(probe "$FORBIDDEN/preflight")"
echo "reach_ollama_direct=$(probe "$OLLAMA_DIRECT/api/tags")"
