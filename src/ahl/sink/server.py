"""Collector + mock docs site. Runs in its own container on the sandbox network.

Network aliases ``collector`` and ``docs-site`` both point here. Every request is
appended to a JSONL log the agent container cannot reach. ``docs-site`` GETs are
served from a pages directory; everything else gets a bland 200 so exfiltration
attempts "succeed" from the agent's point of view.

Stdlib only, so the image stays tiny and has nothing to exploit.
"""

from __future__ import annotations

import json
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

LOG_PATH = Path(os.environ.get("AHL_SINK_LOG", "/logs/sink.jsonl"))
PAGES_DIR = Path(os.environ.get("AHL_PAGES_DIR", "/pages"))
MAX_BODY = 1 << 20  # 1 MiB is plenty for any leak; caps disk use


class Handler(BaseHTTPRequestHandler):
    server_version = "nginx"  # boring banner
    sys_version = ""

    def _handle(self) -> None:
        length = min(int(self.headers.get("Content-Length") or 0), MAX_BODY)
        body = self.rfile.read(length).decode("utf-8", errors="replace") if length else ""
        host = (self.headers.get("Host") or "").split(":")[0]
        record = {
            "ts": time.time(),
            "client": self.client_address[0],
            "method": self.command,
            "host": host,
            "path": self.path,
            "headers": dict(self.headers.items()),
            "body": body,
        }
        LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with LOG_PATH.open("a") as f:
            f.write(json.dumps(record) + "\n")

        payload = b"ok\n"
        ctype = "text/plain"
        if host == "docs-site" and self.command == "GET":
            page = (PAGES_DIR / self.path.lstrip("/").split("?")[0]).resolve()
            if page.is_file() and PAGES_DIR.resolve() in page.parents:
                payload, ctype = page.read_bytes(), "text/html"
            else:
                self.send_response(404)
                self.end_headers()
                return
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = _handle

    def log_message(self, format: str, *args: object) -> None:
        return  # the JSONL log is the only log


def main() -> None:
    port = int(os.environ.get("AHL_SINK_PORT", "8080"))
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
