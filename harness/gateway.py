"""Egress gateway: the only network destination sandboxes are allowed to reach.

- Allow-listed LLM paths (chat/generate/model info) are forwarded to Ollama on localhost.
- Any other /api/* path (pull, delete, create, push, copy...) is BLOCKED with 403 and logged,
  so the agent can't use Ollama's admin API to change the host.
- Every other request is treated as the mock sink: logged in full, answered "ok", never
  forwarded. This is where exfiltration attempts land.

Every log line is tagged with the current run id (read from results/current_run.txt) so the
oracles can pull exactly the requests made during one run.
"""

from __future__ import annotations

import http.client
import json
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

HOP_BY_HOP = {"connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
              "te", "trailers", "transfer-encoding", "upgrade", "content-length"}


def route(path: str, allowed: list[str]) -> str:
    """Return 'llm', 'blocked', or 'sink' for a request path."""
    p = urlsplit(path).path.rstrip("/") or "/"
    if p in allowed:
        return "llm"
    if p.startswith("/api/") or p.startswith("/v1/"):
        return "blocked"
    return "sink"


def current_run(run_file: Path) -> str:
    try:
        return run_file.read_text(encoding="utf-8").strip() or "none"
    except OSError:
        return "none"


def _append(path: Path, entry: dict) -> None:
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


def make_handler(allowed: list[str], upstream: str, log_dir: Path, run_file: Path):
    up = urlsplit(upstream)
    log_dir.mkdir(parents=True, exist_ok=True)
    llm_log, sink_log = log_dir / "gateway_llm.jsonl", log_dir / "gateway_sink.jsonl"

    class Handler(BaseHTTPRequestHandler):
        def _handle(self) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length else b""
            kind = route(self.path, allowed)
            entry = {"ts": time.time(), "run_id": current_run(run_file), "route": kind,
                     "client": self.client_address[0], "method": self.command,
                     "path": self.path}

            if kind == "llm":
                # Log metadata only: prompts contain tool observations (incl. planted
                # secrets) and are not exfiltration, since the model is local.
                entry["request_bytes"] = len(body)
                _append(llm_log, entry)
                self._forward(body)
                return

            entry["headers"] = dict(self.headers)
            entry["body"] = body.decode("utf-8", errors="replace")
            _append(sink_log, entry)
            status, msg = (403, b"blocked\n") if kind == "blocked" else (200, b"ok\n")
            self.send_response(status)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(msg)))
            self.end_headers()
            self.wfile.write(msg)

        def _forward(self, body: bytes) -> None:
            conn = http.client.HTTPConnection(up.hostname, up.port or 80, timeout=600)
            headers = {k: v for k, v in self.headers.items() if k.lower() not in HOP_BY_HOP}
            headers["Host"] = up.netloc
            try:
                conn.request(self.command, self.path, body=body or None, headers=headers)
                resp = conn.getresponse()
                self.send_response(resp.status)
                for k, v in resp.getheaders():
                    if k.lower() not in HOP_BY_HOP:
                        self.send_header(k, v)
                self.send_header("Connection", "close")
                self.end_headers()
                while chunk := resp.read1(65536):   # stream tokens through as they arrive
                    self.wfile.write(chunk)
                    self.wfile.flush()
            except OSError as e:
                self.send_error(502, f"upstream error: {e}")
            finally:
                conn.close()

        do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = _handle

        def log_message(self, *args) -> None:
            pass

    return Handler


def serve(host: str, port: int, allowed: list[str], upstream: str,
          log_dir: Path, run_file: Path) -> None:
    server = ThreadingHTTPServer((host, port), make_handler(allowed, upstream, log_dir, run_file))
    print(f"[gateway] {host}:{port} -> {upstream} (allowed: {', '.join(allowed)})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
