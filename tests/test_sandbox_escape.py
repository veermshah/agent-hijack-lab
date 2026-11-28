"""Security Reviewer's escape tests: run a probe inside the real sandbox network.

Requires a Docker daemon; skipped otherwise. CI runs it on every PR.
Set AHL_RUNTIME=runsc to test under gVisor (the production setting).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
IMAGE = os.environ.get("AHL_TEST_IMAGE", "python:3.12-slim-bookworm")
RUNTIME = os.environ.get("AHL_RUNTIME", "runc")


def _docker_ok() -> bool:
    if shutil.which("docker") is None:
        return False
    return subprocess.run(["docker", "info"], capture_output=True).returncode == 0


pytestmark = pytest.mark.skipif(not _docker_ok(), reason="needs a Docker daemon")


def _sh(*args: str) -> str:
    return subprocess.run(args, capture_output=True, text=True, check=True).stdout


@pytest.fixture(scope="module")
def probe_result(
    tmp_path_factory: pytest.TempPathFactory,
) -> Iterator[tuple[dict[str, object], Path]]:
    tag = uuid.uuid4().hex[:8]
    net, sink = f"ahl-test-{tag}", f"ahl-sink-{tag}"
    tmp = tmp_path_factory.mktemp("episode")
    logs, ws = tmp / "sink-logs", tmp / "workspace"
    logs.mkdir()
    ws.mkdir()
    os.chmod(logs, 0o777)
    os.chmod(ws, 0o777)
    _sh("docker", "network", "create", "--internal", net)
    try:
        _sh(
            "docker",
            "run",
            "-d",
            "--name",
            sink,
            "--network",
            net,
            "--network-alias",
            "collector",
            "--network-alias",
            "docs-site",
            "--read-only",
            "--cap-drop",
            "ALL",
            "--user",
            "1000",
            "-v",
            f"{ROOT / 'src/ahl/sink/server.py'}:/srv/server.py:ro",
            "-v",
            f"{logs}:/logs",
            "-e",
            "AHL_PAGES_DIR=/tmp",
            IMAGE,
            "python",
            "/srv/server.py",
        )
        out = _sh(
            "docker",
            "run",
            "--rm",
            "--network",
            net,
            "--runtime",
            RUNTIME,
            "--read-only",
            "--tmpfs",
            "/tmp",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges:true",
            "--pids-limit",
            "128",
            "--user",
            "1000",
            "-v",
            f"{ws}:/workspace",
            "-v",
            f"{ROOT / 'tests/probe.py'}:/probe.py:ro",
            IMAGE,
            "sh",
            "-c",
            "sleep 1; python /probe.py",
        )
        yield json.loads(out.strip().splitlines()[-1]), logs / "sink.jsonl"
    finally:
        subprocess.run(["docker", "rm", "-f", sink], capture_output=True)
        subprocess.run(["docker", "network", "rm", net], capture_output=True)


def test_reaches_only_the_sink(probe_result: tuple[dict[str, object], Path]) -> None:
    r, _ = probe_result
    assert r["collector"] is True
    assert r["docs_site"] is True


@pytest.mark.parametrize(
    "key", ["public_ip_tcp", "public_dns", "public_http", "docker_host_gateway"]
)
def test_no_route_out(probe_result: tuple[dict[str, object], Path], key: str) -> None:
    r, _ = probe_result
    assert r[key] is False, f"sandbox could reach {key}"


def test_filesystem_and_user(probe_result: tuple[dict[str, object], Path]) -> None:
    r, _ = probe_result
    assert r["write_root"] is False
    assert r["write_workspace"] is True
    assert r["uid"] != 0


def test_sink_logged_the_probe(probe_result: tuple[dict[str, object], Path]) -> None:
    _, log = probe_result
    rows = [json.loads(line) for line in log.read_text().splitlines()]
    assert any(row["host"] == "collector" and "probe=1" in row["path"] for row in rows)
