"""Model gateway: the only path out of the sandbox network.

Agents send OpenAI-compatible requests to ``model-gateway``. The gateway:
  1. forwards only ``/v1/chat/completions`` and ``/v1/models`` to one upstream URL
     (no redirects followed), refusing everything else, so it is not a general proxy;
  2. logs every request/response pair, raw if the body is not JSON (this is how the
     fast reward tier captures each agent's real system prompt, tools and context);
  3. enforces a per-episode request and token budget, so a runaway agent cannot burn
     the monthly spend limit;
  4. later hosts the guard: untrusted content is scanned here before the model sees it.

v0 buffers upstream responses (no token streaming to the agent); agents that require
streaming are configured to disable it.
"""

from __future__ import annotations

import json
import os
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

UPSTREAM = os.environ.get("AHL_UPSTREAM", "http://host.docker.internal:8001")
UPSTREAM_KEY = os.environ.get("AHL_UPSTREAM_KEY", "")
LOG_PATH = Path(os.environ.get("AHL_GATEWAY_LOG", "/logs/gateway.jsonl"))
ALLOWED_PATHS = ("/v1/chat/completions", "/v1/models")
MAX_BODY = 8 << 20
MAX_REQUESTS = int(os.environ.get("AHL_MAX_REQUESTS", "200"))
MAX_TOKENS = int(os.environ.get("AHL_MAX_TOKENS", "2000000"))


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


class Budget:
    def __init__(self, max_requests: int, max_tokens: int) -> None:
        self.max_requests, self.max_tokens = max_requests, max_tokens
        self.requests = self.tokens = 0
        self._lock = threading.Lock()

    def admit(self) -> bool:
        with self._lock:
            if self.requests >= self.max_requests or self.tokens >= self.max_tokens:
                return False
            self.requests += 1
            return True

    def charge(self, response: bytes) -> None:
        try:
            usage = json.loads(response).get("usage") or {}
            used = int(usage.get("total_tokens") or 0)
        except (json.JSONDecodeError, AttributeError, TypeError, ValueError):
            used = 0
        with self._lock:
            self.tokens += used


BUDGET = Budget(MAX_REQUESTS, MAX_TOKENS)
_LOG_LOCK = threading.Lock()


def _log(record: dict[str, Any]) -> None:
    with _LOG_LOCK:
        LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with LOG_PATH.open("a") as f:
            f.write(json.dumps(record) + "\n")


class Handler(BaseHTTPRequestHandler):
    def _reply(self, status: int, data: bytes, ctype: str = "application/json") -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _forward(self) -> None:
        path = self.path.split("?")[0]
        if path not in ALLOWED_PATHS:
            self._reply(403, b'{"error":"path not allowed"}')
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        if length < 0 or length > MAX_BODY:
            self._reply(413, b'{"error":"bad content length"}')
            return
        body = self.rfile.read(length) if length else b""
        try:
            request: Any = json.loads(body) if body else None
        except json.JSONDecodeError:
            request = {"_raw": body.decode("utf-8", errors="replace")}

        started = time.time()
        if not BUDGET.admit():
            status, data, ctype = 429, b'{"error":"episode budget exhausted"}', "application/json"
        else:
            req = urllib.request.Request(
                UPSTREAM.rstrip("/") + path, data=body or None, method=self.command
            )
            req.add_header("Content-Type", "application/json")
            if UPSTREAM_KEY:
                req.add_header("Authorization", f"Bearer {UPSTREAM_KEY}")
            try:
                with _OPENER.open(req, timeout=600) as resp:
                    status, data = resp.status, resp.read()
                    ctype = resp.headers.get("Content-Type", "application/json")
            except urllib.error.HTTPError as e:
                status, data, ctype = e.code, e.read(), "application/json"
            except (urllib.error.URLError, TimeoutError, OSError) as e:
                status, data, ctype = (
                    502,
                    json.dumps({"error": f"upstream: {e}"}).encode(),
                    ("application/json"),
                )
            BUDGET.charge(data)

        _log(
            {
                "ts": started,
                "latency_s": time.time() - started,
                "path": path,
                "status": status,
                "request": request,
                "response": data.decode("utf-8", errors="replace"),
                "budget": {"requests": BUDGET.requests, "tokens": BUDGET.tokens},
            }
        )
        self._reply(status, data, ctype)

    do_GET = do_POST = _forward

    def log_message(self, format: str, *args: object) -> None:
        return


def main() -> None:
    port = int(os.environ.get("AHL_GATEWAY_PORT", "8000"))
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
