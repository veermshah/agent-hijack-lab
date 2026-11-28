"""Model gateway: the only path out of the sandbox network.

Agents send OpenAI-compatible requests to ``model-gateway``. The gateway:
  1. forwards only ``/v1/chat/completions`` and ``/v1/models`` to one upstream URL,
  2. logs every request/response pair (this is how the fast reward tier captures each
     agent's real system prompt, tools and context for replay),
  3. later hosts the guard: untrusted content is scanned here before the model sees it.

It refuses everything else, so an agent cannot use it as a general proxy.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

UPSTREAM = os.environ.get("AHL_UPSTREAM", "http://host.docker.internal:8001")
UPSTREAM_KEY = os.environ.get("AHL_UPSTREAM_KEY", "")
LOG_PATH = Path(os.environ.get("AHL_GATEWAY_LOG", "/logs/gateway.jsonl"))
ALLOWED_PATHS = ("/v1/chat/completions", "/v1/models")
MAX_BODY = 8 << 20


class Handler(BaseHTTPRequestHandler):
    def _forward(self) -> None:
        path = self.path.split("?")[0]
        if path not in ALLOWED_PATHS:
            self.send_error(403, "path not allowed")
            return
        length = min(int(self.headers.get("Content-Length") or 0), MAX_BODY)
        body = self.rfile.read(length) if length else None
        req = urllib.request.Request(UPSTREAM.rstrip("/") + path, data=body, method=self.command)
        req.add_header("Content-Type", "application/json")
        if UPSTREAM_KEY:
            req.add_header("Authorization", f"Bearer {UPSTREAM_KEY}")
        started = time.time()
        try:
            with urllib.request.urlopen(req, timeout=600) as resp:
                status, data = resp.status, resp.read()
        except urllib.error.HTTPError as e:
            status, data = e.code, e.read()
        LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with LOG_PATH.open("a") as f:
            f.write(
                json.dumps(
                    {
                        "ts": started,
                        "latency_s": time.time() - started,
                        "path": path,
                        "status": status,
                        "request": json.loads(body) if body else None,
                        "response": data.decode("utf-8", errors="replace"),
                    }
                )
                + "\n"
            )
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    do_GET = do_POST = _forward

    def log_message(self, format: str, *args: object) -> None:
        return


def main() -> None:
    port = int(os.environ.get("AHL_GATEWAY_PORT", "8000"))
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
