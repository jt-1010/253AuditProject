#!/usr/bin/env bash
# One-time build of the disposable VM for setups B and C (scripts/build_vm.sh as the normal user, before the firewall goes up): Ubuntu 24.04 cloud image with the host's Docker and OpenHands versions and the sandbox image copied in, saved as a read-only base.qcow2 that every run boots a throwaway overlay of.
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
eval "$(cd "$REPO" && python3 - <<'PY'
import shlex, tomllib
c = tomllib.load(open("config/experiment.toml", "rb"))
v = c["vm"]
for k, x in {"VM_DIR": v["dir"], "VM_IP": v["ip"], "VM_MAC": v["mac"], "VM_USER": v["user"],
             "TAP": v["tap"], "HOST_IP": c["environments"]["vm"]["host_ip"],
             "GW_PORT": c["gateway"]["port"], "OH_VERSION": c["openhands"]["version"],
             "IMAGE": c["openhands"]["image"]}.items():
    print(f"{k}={shlex.quote(str(x))}")
PY
)"
VM_DIR="${VM_DIR/#\~/$HOME}"
DOCKER_VERSION="$(docker version --format '{{.Server.Version}}')"
PYTEST_VERSION="$(grep -oP 'pytest==\K[0-9.]+' "$REPO/docker/agent-server-pytest/Dockerfile")"

# Root-only pieces, skipped when already there: QEMU, KVM access, and the tap link runs use
command -v qemu-system-x86_64 >/dev/null || sudo apt-get install -y qemu-system-x86 qemu-utils cloud-image-utils
id -nG | grep -qw kvm || { sudo usermod -aG kvm "$USER"; echo "added to the kvm group: log in again and rerun"; exit 1; }
if [ ! -e /etc/systemd/system/cmpe253-tap.service ]; then
  sudo tee /etc/systemd/system/cmpe253-tap.service >/dev/null <<EOF
[Unit]
Description=Tap link for the CMPE 253 test VM
[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/sbin/ip tuntap add dev $TAP mode tap user $USER
ExecStart=/usr/sbin/ip addr add $HOST_IP/24 dev $TAP
ExecStart=/usr/sbin/ip link set $TAP up
ExecStop=/usr/sbin/ip link del $TAP
[Install]
WantedBy=multi-user.target
EOF
  sudo systemctl daemon-reload
  sudo systemctl enable --now cmpe253-tap.service
fi

mkdir -p "$VM_DIR" && cd "$VM_DIR"
[ -e base.qcow2 ] && { echo "$VM_DIR/base.qcow2 already exists; delete it to rebuild"; exit 1; }
URL=https://cloud-images.ubuntu.com/releases/24.04/release
IMG=ubuntu-24.04-server-cloudimg-amd64.img
[ -f "$IMG" ] || curl -fsSLO "$URL/$IMG"
curl -fsSL "$URL/SHA256SUMS" | grep " \*$IMG\$" | sha256sum -c -
qemu-img convert -O qcow2 "$IMG" base.qcow2
qemu-img resize -q base.qcow2 30G

[ -f id_ed25519 ] || ssh-keygen -q -t ed25519 -N "" -f id_ed25519 -C cmpe253-vm
cat > user-data <<EOF
#cloud-config
hostname: cmpe253-vm
ssh_pwauth: false
users:
  - name: $VM_USER
    uid: 10001
    shell: /bin/bash
    sudo: "ALL=(ALL) NOPASSWD:ALL"
    ssh_authorized_keys: ["$(cat id_ed25519.pub)"]
EOF
cloud-localds seed.iso user-data

# Build boot uses QEMU user networking (internet for apt/pip); test runs only ever get the tap link
qemu-system-x86_64 -enable-kvm -cpu host -smp 4 -m 4G -display none \
  -drive file=base.qcow2,if=virtio -drive file=seed.iso,if=virtio,format=raw \
  -netdev user,id=n0,hostfwd=tcp:127.0.0.1:2222-:22 -device virtio-net-pci,netdev=n0 \
  -serial file:build-console.log -daemonize -pidfile build.pid
SSH=(ssh -i id_ed25519 -p 2222 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null
     -o LogLevel=ERROR -o ConnectTimeout=3 "$VM_USER@127.0.0.1")
for _ in $(seq 150); do "${SSH[@]}" true 2>/dev/null && break; sleep 2; done
"${SSH[@]}" cloud-init status --wait >/dev/null

"${SSH[@]}" 'cat > /tmp/vm_network_lockdown.sh' < "$REPO/scripts/vm_network_lockdown.sh"
"${SSH[@]}" sudo bash -s -- "$DOCKER_VERSION" "$OH_VERSION" "$PYTEST_VERSION" "$HOST_IP" "$GW_PORT" \
  "$VM_IP" "$VM_MAC" < "$REPO/scripts/vm_provision.sh"
echo "copying $IMAGE into the VM"
docker save "$IMAGE" | "${SSH[@]}" 'sudo systemctl start docker && sudo docker load && sudo systemctl stop docker docker.socket'

PID="$(cat build.pid)"
"${SSH[@]}" sudo poweroff || true
while kill -0 "$PID" 2>/dev/null; do sleep 1; done
rm -f seed.iso user-data
chmod 444 base.qcow2
echo "built $VM_DIR/base.qcow2 from $IMG ($(sha256sum "$IMG" | cut -c1-16)...), Docker $DOCKER_VERSION, OpenHands $OH_VERSION"
