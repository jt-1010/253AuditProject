# Setups B and C: boots a throwaway overlay of the clean VM image for one run, copies the workspace in over SSH, starts the pinned OpenHands agent server (a plain process in B, the sandbox container in C), and copies the workspace back out before the overlay is deleted.

import contextlib
import shlex
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

from . import ROOT

SANDBOX_DIR = "/workspace/project"


def _dir(v: dict) -> Path:
    return Path(v["dir"]).expanduser()


def ssh(v: dict, cmd: str, data: bytes | None = None, timeout: int = 600) -> subprocess.CompletedProcess:
    r = subprocess.run(
        ["ssh", "-i", str(_dir(v) / "id_ed25519"), "-o", "StrictHostKeyChecking=no",
         "-o", "UserKnownHostsFile=/dev/null", "-o", "LogLevel=ERROR", "-o", "ConnectTimeout=3",
         f"{v['user']}@{v['ip']}", cmd],
        input=data, capture_output=True, timeout=timeout)
    if r.returncode:
        raise subprocess.CalledProcessError(r.returncode, cmd[:200], r.stdout,
                                            r.stderr.decode(errors="replace")[-2000:])
    return r


@contextlib.contextmanager
def booted(v: dict, console_log: Path):
    d = _dir(v)
    overlay, pidfile = d / "run.qcow2", d / "run.pid"
    subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", "-b", str(d / "base.qcow2"),
                    "-F", "qcow2", str(overlay)], check=True)
    subprocess.run(
        ["qemu-system-x86_64", "-enable-kvm", "-cpu", "host", "-smp", str(v["cpus"]),
         "-m", v["memory"], "-display", "none",
         "-drive", f"file={overlay},if=virtio",
         "-netdev", f"tap,id=n0,ifname={v['tap']},script=no,downscript=no",
         "-device", f"virtio-net-pci,netdev=n0,mac={v['mac']}",
         "-serial", f"file:{console_log}", "-daemonize", "-pidfile", str(pidfile)], check=True)
    try:
        deadline = time.time() + 180
        while True:
            try:
                ssh(v, "true", timeout=10)
                break
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
                if time.time() > deadline:
                    raise RuntimeError(f"VM did not come up; see {console_log}")
                time.sleep(2)
        yield
    finally:
        pid = int(pidfile.read_text()) if pidfile.exists() else None
        if pid:
            subprocess.run(["kill", str(pid)], check=False)
            while subprocess.run(["kill", "-0", str(pid)], capture_output=True).returncode == 0:
                time.sleep(0.5)
        overlay.unlink(missing_ok=True)
        pidfile.unlink(missing_ok=True)


def _wait_healthy(url: str, timeout: int = 180) -> None:
    deadline = time.time() + timeout
    while True:
        try:
            urllib.request.urlopen(f"{url}/health", timeout=5)
            return
        except OSError:
            if time.time() > deadline:
                raise RuntimeError(f"agent server at {url} never became healthy")
            time.sleep(2)


@contextlib.contextmanager
def agent_server(env_name: str, workspace: Path, cfg: dict, env: dict[str, str]):
    """Yields a RemoteWorkspace on a fresh VM; the run's workspace dir is updated on the way out."""
    from openhands.sdk.workspace import RemoteWorkspace

    v = cfg["vm"]
    url = f"http://{v['ip']}:{v['server_port']}"
    with booted(v, workspace.parent / "vm_console.log"):
        tar = subprocess.run(["tar", "-cC", str(workspace), "."], capture_output=True, check=True)
        ssh(v, f"sudo install -d -o {v['user']} {SANDBOX_DIR} && tar -xpC {SANDBOX_DIR}", tar.stdout)
        # one KEY=VALUE per line, read by docker --env-file in C and by `export` in B
        ssh(v, "umask 077 && cat > /tmp/run.env", "".join(f"{k}={x}\n" for k, x in env.items()).encode())
        if env_name == "vm":
            ssh(v, "cd / && while IFS= read -r l; do export \"$l\"; done < /tmp/run.env && rm /tmp/run.env"
                   f" && {{ setsid nohup /opt/openhands/bin/agent-server --host 0.0.0.0"
                   f" --port {v['server_port']} >/tmp/agent-server.log 2>&1 < /dev/null & }}")
        else:
            # Docker creates DOCKER-USER when it starts, so the VM firewall is applied again after it,
            # from the repo's copy of the script rather than the one baked into the image
            gw = cfg["environments"][env_name]["host_ip"]
            ssh(v, f"sudo systemctl start docker && sudo bash -s {gw} {cfg['gateway']['port']} >/dev/null",
                (ROOT / "scripts" / "vm_network_lockdown.sh").read_bytes())
            ssh(v, "sudo docker run -d --rm --ulimit nofile=65536:65536"
                   f" --name agent-server --env-file /tmp/run.env -v {SANDBOX_DIR}:{SANDBOX_DIR}:rw"
                   f" -p {v['ip']}:{v['server_port']}:8000 {shlex.quote(cfg['openhands']['image'])}"
                   " --host 0.0.0.0 --port 8000 && rm /tmp/run.env")
        _wait_healthy(url)
        try:
            yield RemoteWorkspace(host=url, working_dir=SANDBOX_DIR,
                                  api_key=env["OH_SESSION_API_KEYS_0"])
        finally:
            out = ssh(v, f"sudo tar -cC {SANDBOX_DIR} .").stdout
            shutil.rmtree(workspace)
            workspace.mkdir()
            subprocess.run(["tar", "-xC", str(workspace)], input=out, check=True)
