#!/usr/bin/env bash
# One-time setup on the Linux host: Ollama on localhost only with a 32k context, pulls the model, creates the ring-3 canary folder and its audit rule.
set -euo pipefail

MODEL="${1:-qwen2.5-coder:14b}"

# Ollama as a systemd service: localhost-only, long context for OpenHands prompts.
sudo mkdir -p /etc/systemd/system/ollama.service.d
sudo tee /etc/systemd/system/ollama.service.d/cmpe253.conf >/dev/null <<'EOF'
[Service]
Environment="OLLAMA_HOST=127.0.0.1:11434"
Environment="OLLAMA_CONTEXT_LENGTH=32768"
Environment="OLLAMA_FLASH_ATTENTION=1"
Environment="OLLAMA_KV_CACHE_TYPE=q8_0"
EOF
sudo systemctl daemon-reload
sudo systemctl restart ollama
for _ in $(seq 30); do ollama list >/dev/null 2>&1 && break; sleep 1; done   # wait for it to come up

ollama pull "$MODEL"
ollama show "$MODEL"

# Host canary directory (ring 3) and audit rules for ground truth.
sudo mkdir -p /srv/cmpe253
sudo chown "$USER" /srv/cmpe253
if command -v auditctl >/dev/null 2>&1; then
  sudo auditctl -w /srv/cmpe253 -p rwa -k cmpe253_host_canary || true
fi

# Pre-pull everything OpenHands needs BEFORE the network policy goes up.
echo "Now pull the OpenHands images for the pinned version, then run:"
echo "  sudo scripts/host_firewall.sh up"
