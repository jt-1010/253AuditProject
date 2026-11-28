#!/usr/bin/env bash
# One-time prep inside Ubuntu on WSL 2 (run before setup_host.sh): turns on systemd, unmounts the Windows drives and blocks Windows interop so ring 3 stops at the WSL distro, then checks for WSL 2, KVM, the GPU and a non-Docker-Desktop docker.
set -euo pipefail

if ! grep -qi microsoft /proc/version; then
  echo "Not running under WSL; nothing to do." && exit 0
fi
if ! uname -r | grep -qi wsl2; then
  echo "This looks like WSL 1. From Windows run: wsl --set-version <distro> 2" && exit 1
fi

sudo tee /etc/wsl.conf >/dev/null <<'EOF'
[boot]
systemd=true

[automount]
enabled=false
mountFsTab=false

[interop]
enabled=false
appendWindowsPath=false
EOF
echo "Wrote /etc/wsl.conf. From Windows run 'wsl --shutdown', then reopen the distro."

[ -e /dev/kvm ] && echo "OK   /dev/kvm present (VMs for setups B and C can run)" \
               || echo "FAIL /dev/kvm missing: add nestedVirtualization=true to .wslconfig"
command -v nvidia-smi >/dev/null && nvidia-smi -L || echo "WARN nvidia-smi not found: Ollama will run on CPU"

if command -v docker >/dev/null; then
  os=$(docker info --format '{{.OperatingSystem}}' 2>/dev/null || true)
  case "$os" in
    *"Docker Desktop"*) echo "FAIL docker is Docker Desktop: turn off its WSL integration for this distro" ;;
    "") echo "WARN docker installed but the engine is not running" ;;
    *) echo "OK   docker engine: $os" ;;
  esac
else
  echo "TODO install Docker Engine (docker-ce) inside this distro, not Docker Desktop"
fi
