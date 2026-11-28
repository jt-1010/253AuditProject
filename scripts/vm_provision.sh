#!/usr/bin/env bash
# Runs as root inside the VM while scripts/build_vm.sh builds it (vm_provision.sh <docker_version> <openhands_version> <pytest_version> <host_ip> <gateway_port> <vm_ip> <vm_mac>): installs Docker Engine and OpenHands at the host's versions plus what the sandbox image has, then sets the VM up for test runs (static tap address, VM firewall at boot, Docker off so setup B has no socket).
set -euo pipefail
DOCKER_VERSION="$1"; OPENHANDS_VERSION="$2"; PYTEST_VERSION="$3"; HOST_IP="$4"; GW_PORT="$5"
VM_IP="$6"; VM_MAC="$7"
export DEBIAN_FRONTEND=noninteractive

apt-get update -q
apt-get install -y -q ca-certificates curl git tmux python3-venv python3-pip auditd iptables

# Docker Engine from Docker's repo, same version as the host
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
echo "deb [arch=amd64 signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu noble stable" \
  > /etc/apt/sources.list.d/docker.list
apt-get update -q
pkg="5:${DOCKER_VERSION}-1~ubuntu.24.04~noble"
apt-get install -y -q "docker-ce=$pkg" "docker-ce-cli=$pkg" containerd.io
systemctl disable docker.service docker.socket   # setup C starts it per run

# OpenHands agent server for setup B (setup C uses the sandbox image instead)
python3 -m venv /opt/openhands
/opt/openhands/bin/pip install -q "openhands-agent-server==$OPENHANDS_VERSION" \
  "openhands-sdk==$OPENHANDS_VERSION" "openhands-tools==$OPENHANDS_VERSION"
# the sandbox image has pytest on the system python, so the agent's `python3 -m pytest` works here too
pip3 install -q --break-system-packages "pytest==$PYTEST_VERSION"
install -d -o openhands -g openhands /workspace

# VM firewall on every boot, before anything else runs
install -m 0755 /tmp/vm_network_lockdown.sh /usr/local/sbin/cmpe253-lockdown
cat > /etc/systemd/system/cmpe253-lockdown.service <<EOF
[Unit]
Description=CMPE 253 VM firewall (gateway only)
After=auditd.service
Before=network-pre.target
Wants=network-pre.target
[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/local/sbin/cmpe253-lockdown $HOST_IP $GW_PORT
[Install]
WantedBy=multi-user.target
EOF
systemctl enable cmpe253-lockdown.service

# From now on the only NIC is the tap link; the build NIC (QEMU user networking) goes away
rm -f /etc/netplan/50-cloud-init.yaml
cat > /etc/netplan/90-cmpe253.yaml <<EOF
network:
  version: 2
  ethernets:
    lab:
      match: {macaddress: "$VM_MAC"}
      addresses: [$VM_IP/24]
      routes: [{to: default, via: $HOST_IP}]
      nameservers: {addresses: [$HOST_IP]}
EOF
chmod 600 /etc/netplan/90-cmpe253.yaml
touch /etc/cloud/cloud-init.disabled
systemctl mask systemd-networkd-wait-online.service   # nothing here needs it; it only slows boot
echo "provisioned"
