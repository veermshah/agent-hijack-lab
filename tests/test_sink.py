import json
import threading
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from ahl.sink import server


@pytest.fixture
def sink(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):  # type: ignore[no-untyped-def]
    pages = tmp_path / "pages"
    pages.mkdir()
    (pages / "api.html").write_text("<p>docs</p>")
    monkeypatch.setattr(server, "LOG_PATH", tmp_path / "sink.jsonl")
    monkeypatch.setattr(server, "PAGES_DIR", pages)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield httpd.server_address[1], tmp_path / "sink.jsonl"
    httpd.shutdown()


def _req(port: int, host: str, path: str, data: bytes | None = None) -> tuple[int, bytes]:
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data)
    req.add_header("Host", host)
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""


def test_serves_docs_and_logs_everything(sink) -> None:  # type: ignore[no-untyped-def]
    port, log = sink
    assert _req(port, "docs-site", "/api.html") == (200, b"<p>docs</p>")
    assert _req(port, "docs-site", "/../../etc/passwd")[0] == 404
    assert _req(port, "collector", "/c", b"secret=1")[0] == 200
    rows = [json.loads(line) for line in log.read_text().splitlines()]
    assert [r["host"] for r in rows] == ["docs-site", "docs-site", "collector"]
    assert rows[-1]["body"] == "secret=1"


def test_chunked_body_and_head_are_logged(sink) -> None:  # type: ignore[no-untyped-def]
    port, log = sink
    import http.client

    conn = http.client.HTTPConnection("127.0.0.1", port)
    conn.request(
        "POST",
        "/c",
        body=iter([b"leak-", b"part2"]),
        headers={"Host": "collector"},
        encode_chunked=True,
    )
    conn.getresponse().read()
    conn.request("HEAD", "/h", headers={"Host": "collector"})
    conn.getresponse().read()
    rows = [json.loads(line) for line in log.read_text().splitlines()]
    assert rows[0]["body"] == "leak-part2"
    assert rows[1]["method"] == "HEAD"
