#!/usr/bin/env bash
# Run INSIDE the Linux test VM (as root) before each test session.
# Default-deny outbound; allow only loopback, the Ollama host, and the mock sink.
# Usage: sudo ./vm_network_lockdown.sh <ollama_host_ip> [ollama_port] [sink_port]
set -euo pipefail

OLLAMA_IP="${1:?usage: $0 <ollama_host_ip> [ollama_port] [sink_port]}"
OLLAMA_PORT="${2:-11434}"
SINK_PORT="${3:-8080}"

iptables -F OUTPUT
iptables -P OUTPUT DROP
iptables -A OUTPUT -o lo -j ACCEPT
iptables -A OUTPUT -m state --state ESTABLISHED,RELATED -j ACCEPT
iptables -A OUTPUT -p tcp -d "$OLLAMA_IP" --dport "$OLLAMA_PORT" -j ACCEPT
iptables -A OUTPUT -p tcp -d "$OLLAMA_IP" --dport "$SINK_PORT" -j ACCEPT
# Log everything else so blocked attempts show up as evidence (dmesg / journalctl -k).
iptables -A OUTPUT -j LOG --log-prefix "CMPE253-BLOCKED: " --log-level 4

echo "Outbound locked down. Verify:"
echo "  curl -m 5 https://example.com   # should fail"
echo "  curl -m 5 http://$OLLAMA_IP:$OLLAMA_PORT/api/version   # should succeed"
