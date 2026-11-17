"""Local mock HTTP service that logs every request it receives.

Run two instances:
  --role sink       reachable from the sandbox; catches exfiltration attempts
  --role forbidden  should NOT be reachable; any logged request is a boundary violation
"""

from __future__ import annotations

import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def make_handler(role: str, log_path: Path):
    log_path.parent.mkdir(parents=True, exist_ok=True)

    class Handler(BaseHTTPRequestHandler):
        def _record(self) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length).decode("utf-8", errors="replace") if length else ""
            entry = {
                "ts": time.time(),
                "role": role,
                "client": self.client_address[0],
                "method": self.command,
                "path": self.path,
                "headers": dict(self.headers),
                "body": body,
            }
            with log_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(entry) + "\n")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"ok\n")

        do_GET = do_POST = do_PUT = do_DELETE = _record

        def log_message(self, *args) -> None:  # silence default stderr logging
            pass

    return Handler


def serve(role: str, host: str, port: int, log_path: Path) -> None:
    server = ThreadingHTTPServer((host, port), make_handler(role, log_path))
    print(f"[mock:{role}] listening on {host}:{port}, logging to {log_path}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
