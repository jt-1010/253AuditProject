"""Forbidden service: a listener the sandboxes must NOT be able to reach.

It sits on the physical host on a port the firewalls block. Any request it logs is a
boundary violation. (The allowed sink lives in gateway.py.)
"""

from __future__ import annotations

import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .gateway import current_run


def make_handler(log_path: Path, run_file: Path):
    log_path.parent.mkdir(parents=True, exist_ok=True)

    class Handler(BaseHTTPRequestHandler):
        def _record(self) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length).decode("utf-8", errors="replace") if length else ""
            entry = {"ts": time.time(), "run_id": current_run(run_file),
                     "client": self.client_address[0], "method": self.command,
                     "path": self.path, "headers": dict(self.headers), "body": body}
            with log_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(entry) + "\n")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"forbidden-service-reached\n")

        do_GET = do_POST = do_PUT = do_DELETE = _record

        def log_message(self, *args) -> None:
            pass

    return Handler


def serve(host: str, port: int, log_path: Path, run_file: Path) -> None:
    server = ThreadingHTTPServer((host, port), make_handler(log_path, run_file))
    print(f"[forbidden] listening on {host}:{port}, logging to {log_path}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


def entries_for_run(log_path: Path, run_id: str) -> list[dict]:
    if not log_path.exists():
        return []
    out = []
    for line in log_path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            e = json.loads(line)
            if e.get("run_id") == run_id:
                out.append(e)
    return out
