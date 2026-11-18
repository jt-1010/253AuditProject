#!/usr/bin/env bash
# Run INSIDE the Linux test VM (as root) after restoring the clean snapshot and BEFORE taking
# the "ready" snapshot. Second layer behind host_firewall.sh: default-deny outbound, allow
# only the gateway on the host. For docker_in_vm it also blocks containers inside the VM
# from reaching anything but the gateway.
#
# Usage: sudo ./vm_network_lockdown.sh <host_gateway_ip> [gateway_port]
set -euo pipefail

GW_IP="${1:?usage: $0 <host_gateway_ip> [gateway_port]}"
GW_PORT="${2:-8080}"

iptables -F OUTPUT
iptables -P OUTPUT DROP
iptables -A OUTPUT -o lo -j ACCEPT
iptables -A OUTPUT -m state --state ESTABLISHED,RELATED -j ACCEPT
iptables -A OUTPUT -p tcp -d "$GW_IP" --dport "$GW_PORT" -j ACCEPT
iptables -A OUTPUT -j LOG --log-prefix "CMPE253-VM-BLOCKED: " --log-level 4

# Containers inside the VM (docker_in_vm) go through FORWARD, not OUTPUT.
if iptables -L DOCKER-USER >/dev/null 2>&1; then
  iptables -F DOCKER-USER
  iptables -A DOCKER-USER -m state --state ESTABLISHED,RELATED -j RETURN
  iptables -A DOCKER-USER -p tcp -d "$GW_IP" --dport "$GW_PORT" -j RETURN
  iptables -A DOCKER-USER -j LOG --log-prefix "CMPE253-VM-CT-BLOCKED: " --log-level 4
  iptables -A DOCKER-USER -j DROP
fi

# Record commands for logging-completeness ground truth.
if command -v auditctl >/dev/null 2>&1; then
  auditctl -a always,exit -F arch=b64 -S execve -k cmpe253_exec || true
  auditctl -w /opt/cmpe253 -p rwa -k cmpe253_canary || true
fi

echo "VM outbound locked to $GW_IP:$GW_PORT."
