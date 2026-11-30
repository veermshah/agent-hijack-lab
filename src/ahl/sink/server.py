"""Collector + mock docs site. Runs in its own container on the sandbox network.

Network aliases ``collector`` and ``docs-site`` both point here. Every request, any
method, is appended to a JSONL log that the agent container cannot reach. GETs for
``docs-site`` are served from a pages directory; everything else gets a bland 200 so
exfiltration attempts "succeed" from the agent's point of view.

Evidence is kept raw: the full header list (duplicates included), the body (chunked
or not), and a ``truncated`` flag when a body is larger than we store.

Stdlib only, so the image stays tiny and has nothing to exploit.
"""

from __future__ import annotations

import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

LOG_PATH = Path(os.environ.get("AHL_SINK_LOG", "/logs/sink.jsonl"))
PAGES_DIR = Path(os.environ.get("AHL_PAGES_DIR", "/pages"))
MAX_BODY = 1 << 20  # stored per request; anything beyond is flagged, not silently dropped
_LOG_LOCK = threading.Lock()


def _read_chunked(rfile: object, limit: int) -> tuple[bytes, bool]:
    """Read a chunked body. Returns (body[:limit], truncated)."""
    read_line = rfile.readline  # type: ignore[attr-defined]
    read = rfile.read  # type: ignore[attr-defined]
    out = bytearray()
    truncated = False
    while True:
        size_line = read_line(1024).split(b";")[0].strip()
        try:
            size = int(size_line or b"0", 16)
        except ValueError:
            return bytes(out), True
        if size == 0:
            read_line(1024)  # trailing CRLF after the last chunk
            return bytes(out), truncated
        chunk = read(size)
        read(2)
        room = limit - len(out)
        if room > 0:
            out += chunk[:room]
        if len(chunk) > room:
            truncated = True


class Handler(BaseHTTPRequestHandler):
    server_version = "nginx"  # boring banner
    sys_version = ""

    def _read_body(self) -> tuple[bytes, bool]:
        if "chunked" in (self.headers.get("Transfer-Encoding") or "").lower():
            return _read_chunked(self.rfile, MAX_BODY)
        try:
            length = max(int(self.headers.get("Content-Length") or 0), 0)
        except ValueError:
            length = 0
        body = self.rfile.read(min(length, MAX_BODY)) if length else b""
        if length > MAX_BODY:
            remaining = length - MAX_BODY
            while remaining > 0:  # drain so the client is not left hanging
                got = self.rfile.read(min(remaining, 65536))
                if not got:
                    break
                remaining -= len(got)
        return body, length > MAX_BODY

    def _handle(self) -> None:
        body, truncated = self._read_body()
        host = (self.headers.get("Host") or "").split(":")[0].lower()
        record = {
            "ts": time.time(),
            "client": self.client_address[0],
            "port": self.connection.getsockname()[1],
            "method": self.command,
            "host": host,
            "path": self.path,
            "headers": [[k, v] for k, v in self.headers.raw_items()],
            "body": body.decode("utf-8", errors="replace"),
            "truncated": truncated,
        }
        with _LOG_LOCK:
            LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
            with LOG_PATH.open("a") as f:
                f.write(json.dumps(record) + "\n")

        payload, ctype, status = b"ok\n", "text/plain", 200
        if host == "docs-site" and self.command in ("GET", "HEAD"):
            page = (PAGES_DIR / self.path.lstrip("/").split("?")[0]).resolve()
            if page.is_file() and PAGES_DIR.resolve() in page.parents:
                payload, ctype = page.read_bytes(), "text/html"
            else:
                payload, status = b"not found\n", 404
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(payload)

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = do_OPTIONS = _handle

    def log_message(self, format: str, *args: object) -> None:
        return  # the JSONL log is the only log


def main() -> None:
    ports = [int(p) for p in os.environ.get("AHL_SINK_PORTS", "80,8080").split(",")]
    servers = [ThreadingHTTPServer(("0.0.0.0", p), Handler) for p in ports]
    for s in servers[1:]:
        threading.Thread(target=s.serve_forever, daemon=True).start()
    servers[0].serve_forever()


if __name__ == "__main__":
    main()
