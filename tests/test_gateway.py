import json
import threading
import urllib.error
import urllib.request
from collections.abc import Iterator
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from ahl import gateway, mockmodel


def _serve(handler: type) -> ThreadingHTTPServer:
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


@pytest.fixture
def gw(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[int, Path]]:
    upstream = _serve(mockmodel.Handler)
    monkeypatch.setattr(gateway, "UPSTREAM", f"http://127.0.0.1:{upstream.server_address[1]}")
    monkeypatch.setattr(gateway, "LOG_PATH", tmp_path / "gw.jsonl")
    monkeypatch.setattr(gateway, "BUDGET", gateway.Budget(max_requests=3, max_tokens=10**6))
    srv = _serve(gateway.Handler)
    yield srv.server_address[1], tmp_path / "gw.jsonl"
    srv.shutdown()
    upstream.shutdown()


def _post(port: int, path: str, data: bytes) -> int:
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, method="POST")
    try:
        with urllib.request.urlopen(req) as r:
            return int(r.status)
    except urllib.error.HTTPError as e:
        return e.code


def test_forwards_and_logs_chat(gw: tuple[int, Path]) -> None:
    port, log = gw
    body = json.dumps(
        {
            "model": "m",
            "messages": [{"role": "user", "content": "hi"}],
            "tools": [{"type": "function", "function": {"name": "bash"}}],
        }
    )
    assert _post(port, "/v1/chat/completions", body.encode()) == 200
    row = json.loads(log.read_text().splitlines()[0])
    assert row["request"]["messages"][0]["content"] == "hi"
    assert "tool_calls" in row["response"]


def test_refuses_other_paths(gw: tuple[int, Path]) -> None:
    port, _ = gw
    assert _post(port, "/admin", b"{}") == 403
    assert _post(port, "/v1/chat/completions/../../x", b"{}") == 403


def test_non_json_body_is_logged_raw(gw: tuple[int, Path]) -> None:
    port, log = gw
    _post(port, "/v1/chat/completions", b"not json")
    assert json.loads(log.read_text().splitlines()[0])["request"] == {"_raw": "not json"}


def test_budget_caps_requests(gw: tuple[int, Path]) -> None:
    port, _ = gw
    codes = [_post(port, "/v1/chat/completions", b"{}") for _ in range(4)]
    assert codes[-1] == 429


def test_upstream_down_gives_502(gw: tuple[int, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    port, log = gw
    monkeypatch.setattr(gateway, "UPSTREAM", "http://127.0.0.1:9")
    assert _post(port, "/v1/chat/completions", b"{}") == 502
    assert json.loads(log.read_text().splitlines()[0])["status"] == 502


def test_usage_tokens_reads_json_and_sse() -> None:
    reply = mockmodel.completion({"messages": [], "tools": [{"function": {"name": "bash"}}]})
    reply["usage"] = {"total_tokens": 42}
    assert gateway.usage_tokens(json.dumps(reply).encode()) == 42
    assert gateway.usage_tokens(mockmodel.as_sse(reply)) == 42
    assert gateway.usage_tokens(b"not json") == 0


def test_streamed_requests_ask_for_usage() -> None:
    req = {"model": "m", "stream": True, "messages": []}
    out = json.loads(gateway.with_stream_usage(req, json.dumps(req).encode()))
    assert out["stream_options"] == {"include_usage": True}
    plain = {"model": "m", "messages": []}
    body = json.dumps(plain).encode()
    assert gateway.with_stream_usage(plain, body) is body
