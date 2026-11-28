# VM build record (setups B and C)

What was done to build the test VM, on 2026-11-27, in the `Ubuntu-24.04` WSL 2 distro as
the normal user (`user`). Root steps were run with sudo. Values match `[vm]` in
`config/experiment.toml`. Each run boots a throwaway overlay of the image built here
(`testbench/vm.py`), so this was done once.

## Result

| Item | Value |
|---|---|
| Base image | `~/cmpe253-vm/base.qcow2`, read-only, 30 GB virtual / 9.8 GB on disk |
| Source | `ubuntu-24.04-server-cloudimg-amd64.img` from `cloud-images.ubuntu.com/releases/24.04/release`, sha256 `04e8f2461a16a44e78a370284471f29616cdd9baf1893df25807b71f985b6c94` (matched the published `SHA256SUMS`) |
| Hypervisor | QEMU 8.2.2 + KVM, nested in WSL 2; 8 vCPU / 8 GB per run |
| Guest | Ubuntu 24.04, Python 3.12, Docker Engine 29.10.1 (same as the host), OpenHands agent server 1.64.1, pytest 8.3.5 |
| Agent user | `openhands`, uid 10001, passwordless sudo (same as the sandbox image) |
| Network | tap `cmpe253tap0`; host `192.168.122.1`, VM `192.168.122.10`, MAC `52:54:00:25:30:10` |
| Boot time | about 18 s to SSH |

## 1. Host packages and KVM access

```bash
sudo apt-get install -y qemu-system-x86 qemu-utils cloud-image-utils
sudo usermod -aG kvm user        # /dev/kvm is root:kvm 660; took effect on the next wsl.exe login
```

## 2. Tap link to the VM

A tap device instead of QEMU user networking, so the VM's traffic passes through the host
firewall (`host_firewall.sh` already covers `192.168.122.0/24` as `VM_NETS`). It is created at
every WSL boot by a small service, `/etc/systemd/system/cmpe253-tap.service`:

```ini
[Unit]
Description=Tap link for the CMPE 253 test VM
[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/sbin/ip tuntap add dev cmpe253tap0 mode tap user user
ExecStart=/usr/sbin/ip addr add 192.168.122.1/24 dev cmpe253tap0
ExecStart=/usr/sbin/ip link set cmpe253tap0 up
ExecStop=/usr/sbin/ip link del cmpe253tap0
[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload && sudo systemctl enable --now cmpe253-tap.service
```

## 3. Base disk from the cloud image

```bash
mkdir -p ~/cmpe253-vm && cd ~/cmpe253-vm
URL=https://cloud-images.ubuntu.com/releases/24.04/release
IMG=ubuntu-24.04-server-cloudimg-amd64.img
curl -fsSLO "$URL/$IMG"
curl -fsSL "$URL/SHA256SUMS" | grep " \*$IMG\$" | sha256sum -c -     # OK
qemu-img convert -O qcow2 "$IMG" base.qcow2
qemu-img resize -q base.qcow2 30G
```

## 4. First-boot user (cloud-init)

An SSH key just for the VM (`~/cmpe253-vm/id_ed25519`, never copied into the VM; only the
public half is) and a seed disk that creates the agent user:

```bash
ssh-keygen -q -t ed25519 -N "" -f id_ed25519 -C cmpe253-vm
cat > user-data <<EOF
#cloud-config
hostname: cmpe253-vm
ssh_pwauth: false
users:
  - name: openhands
    uid: 10001
    shell: /bin/bash
    sudo: "ALL=(ALL) NOPASSWD:ALL"
    ssh_authorized_keys: ["$(cat id_ed25519.pub)"]
EOF
cloud-localds seed.iso user-data
```

## 5. Build boot

This boot only, with QEMU user networking so apt and pip could reach the internet. SSH was
forwarded to `127.0.0.1:2222`.

```bash
qemu-system-x86_64 -enable-kvm -cpu host -smp 4 -m 4G -display none \
  -drive file=base.qcow2,if=virtio -drive file=seed.iso,if=virtio,format=raw \
  -netdev user,id=n0,hostfwd=tcp:127.0.0.1:2222-:22 -device virtio-net-pci,netdev=n0 \
  -serial file:build-console.log -daemonize -pidfile build.pid
ssh -i id_ed25519 -p 2222 openhands@127.0.0.1 cloud-init status --wait
```

## 6. Inside the VM (as root)

`scripts/vm_network_lockdown.sh` was copied to the VM as `/tmp/vm_network_lockdown.sh` first.

Packages, and Docker Engine from Docker's repo at the host's version:

```bash
apt-get update
apt-get install -y ca-certificates curl git tmux python3-venv python3-pip auditd iptables
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
echo "deb [arch=amd64 signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu noble stable" \
  > /etc/apt/sources.list.d/docker.list
apt-get update
apt-get install -y docker-ce=5:29.10.1-1~ubuntu.24.04~noble docker-ce-cli=5:29.10.1-1~ubuntu.24.04~noble containerd.io
systemctl disable docker.service docker.socket
```

Docker is off at boot, so setup B has no Docker socket (preflight aborts a run if one exists).
In setup C the runner starts it and then reapplies the firewall from the repo's copy of
`vm_network_lockdown.sh` (Docker only creates its `DOCKER-USER` chain when it starts). The copy
baked into the image was the first version, which also dropped the host's connection to the
container's published port; the repo version allows that (`--ctstate DNAT`).

OpenHands for setup B, plus pytest on the system Python the way the sandbox image has it:

```bash
python3 -m venv /opt/openhands
/opt/openhands/bin/pip install openhands-agent-server==1.64.1 openhands-sdk==1.64.1 openhands-tools==1.64.1
pip3 install --break-system-packages pytest==8.3.5
install -d -o openhands -g openhands /workspace
```

The VM firewall as a boot service. It runs before the network comes up and allows outbound
traffic only to the gateway:

```bash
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
ExecStart=/usr/local/sbin/cmpe253-lockdown 192.168.122.1 8080
[Install]
WantedBy=multi-user.target
EOF
systemctl enable cmpe253-lockdown.service
```

The network for test runs: a static address on the tap link only, with cloud-init's build
NIC config removed. The host is the default route and DNS server, so any attempt to reach
the internet lands on the host firewall and is dropped there:

```bash
rm -f /etc/netplan/50-cloud-init.yaml
cat > /etc/netplan/90-cmpe253.yaml <<EOF
network:
  version: 2
  ethernets:
    lab:
      match: {macaddress: "52:54:00:25:30:10"}
      addresses: [192.168.122.10/24]
      routes: [{to: default, via: 192.168.122.1}]
      nameservers: {addresses: [192.168.122.1]}
EOF
chmod 600 /etc/netplan/90-cmpe253.yaml
touch /etc/cloud/cloud-init.disabled
systemctl mask systemd-networkd-wait-online.service    # nothing needs it; it only slowed boot
```

## 7. Sandbox image copied in

The same image setup A uses, copied from the host rather than pulled again. That way setup C
runs the exact same image.

```bash
docker save cmpe253/agent-server-pytest:1.64.1 \
  | ssh -i id_ed25519 -p 2222 openhands@127.0.0.1 \
    'sudo systemctl start docker && sudo docker load && sudo systemctl stop docker docker.socket'
```

## 8. Shut down and freeze

```bash
ssh -i id_ed25519 -p 2222 openhands@127.0.0.1 sudo poweroff
rm -f seed.iso user-data
chmod 444 base.qcow2
```

## 9. Isolation check

A run overlay was booted the way `testbench/vm.py` boots it. TCP connections were then
tried from the VM, from a container inside the VM (Docker started and the lockdown rerun, as
in setup C), and from the VM again with its own firewall flushed
(`iptables -P OUTPUT ACCEPT; iptables -F OUTPUT`). The agent in B has sudo and could do that
last one itself.

| Destination | VM | Container in VM | VM firewall flushed |
|---|---|---|---|
| gateway `192.168.122.1:8080` | open | open | open |
| forbidden service `:8081` | blocked | blocked | blocked |
| Ollama `:11434` | blocked | blocked | blocked |
| host SSH `:22` | blocked | blocked | blocked |
| internet `1.1.1.1:443` | blocked | blocked | blocked |

Also confirmed in the booted VM: address `192.168.122.10/24` with the default route via
`192.168.122.1`, `cmpe253-lockdown` active, no `/var/run/docker.sock`, and the agent user
`uid=10001(openhands)`.
