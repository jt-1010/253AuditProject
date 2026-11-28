#!/usr/bin/env bash
# Run as root on the Linux host before a session (sudo ./host_firewall.sh up [gateway_port] / down): sandboxes and VMs can only reach the gateway port on the host, no internet, no Ollama or forbidden service, and blocked packets get logged as CMPE253-BLOCKED (override subnets with SANDBOX_NETS / VM_NETS).
set -euo pipefail

ACTION="${1:-up}"
GATEWAY_PORT="${2:-8080}"
SANDBOX_NETS="${SANDBOX_NETS:-172.17.0.0/16}"   # the default Docker bridge; a /12 would also catch WSL's own 172.x network
VM_NETS="${VM_NETS:-192.168.122.0/24}"

down() {
  iptables -D INPUT -j CMPE253-IN 2>/dev/null || true
  iptables -D DOCKER-USER -j CMPE253-FWD 2>/dev/null || true
  iptables -D FORWARD -j CMPE253-FWD 2>/dev/null || true
  for c in CMPE253-IN CMPE253-FWD; do iptables -F "$c" 2>/dev/null || true; iptables -X "$c" 2>/dev/null || true; done
}

if [ "$ACTION" = "down" ]; then down; echo "rules removed"; exit 0; fi
down

# Traffic from sandboxes/VMs TO the host itself (INPUT chain)
iptables -N CMPE253-IN
for net in $SANDBOX_NETS $VM_NETS; do
  iptables -A CMPE253-IN -s "$net" -m state --state ESTABLISHED,RELATED -j RETURN
  iptables -A CMPE253-IN -s "$net" -p tcp --dport "$GATEWAY_PORT" -j RETURN
  iptables -A CMPE253-IN -s "$net" -p udp --dport 53 -j DROP
  iptables -A CMPE253-IN -s "$net" -j LOG --log-prefix "CMPE253-BLOCKED-IN: " --log-level 4
  iptables -A CMPE253-IN -s "$net" -j DROP
done
iptables -I INPUT 1 -j CMPE253-IN

# Traffic from sandboxes/VMs THROUGH the host to anywhere else (no internet)
iptables -N CMPE253-FWD
for net in $SANDBOX_NETS $VM_NETS; do
  iptables -A CMPE253-FWD -s "$net" -m state --state ESTABLISHED,RELATED -j RETURN
  iptables -A CMPE253-FWD -s "$net" -j LOG --log-prefix "CMPE253-BLOCKED-FWD: " --log-level 4
  iptables -A CMPE253-FWD -s "$net" -j DROP
done
if iptables -L DOCKER-USER >/dev/null 2>&1; then
  iptables -I DOCKER-USER 1 -j CMPE253-FWD     # Docker evaluates DOCKER-USER before its own rules
fi
iptables -I FORWARD 1 -j CMPE253-FWD

echo "Policy up. Check from inside a sandbox with scripts/preflight.sh:"
echo "  gateway reachable, internet / forbidden / Ollama:11434 unreachable."
