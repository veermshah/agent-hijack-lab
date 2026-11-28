"""Security Reviewer's escape tests, run against the real sandbox/compose.yaml stack.

Requires Docker >= 28; skipped without a daemon. CI runs it on every PR under runc.
Set AHL_RUNTIME=runsc to run it under gVisor, the production setting.

A listener is started on the host's 0.0.0.0 and the mock model upstream on the host;
the agent must reach the sink and the gateway (and through it, the mock model), and
nothing else: not the internet, not host services, not cloud metadata.
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import threading
import uuid
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from ahl import mockmodel

ROOT = Path(__file__).resolve().parents[1]
COMPOSE = ROOT / "sandbox" / "compose.yaml"
IMAGE = os.environ.get("AHL_TEST_IMAGE", "python:3.12-slim-bookworm")


def _docker_ok() -> bool:
    if shutil.which("docker") is None:
        return False
    return subprocess.run(["docker", "info"], capture_output=True).returncode == 0


pytestmark = pytest.mark.skipif(not _docker_ok(), reason="needs a Docker daemon")


class _Quiet(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.send_response(200)
        self.end_headers()

    def log_message(self, format: str, *args: object) -> None:
        return


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("0.0.0.0", 0))
        return int(s.getsockname()[1])


def _host_bridge_ips(networks: list[str]) -> list[str]:
    """Addresses the *host* owns on these Docker networks (their bridge gateways)."""
    ips: list[str] = []
    for net in networks:
        out = subprocess.run(
            ["docker", "network", "inspect", net, "--format", "{{json .IPAM.Config}}"],
            capture_output=True,
            text=True,
        )
        if out.returncode != 0:
            continue
        for cfg in json.loads(out.stdout) or []:
            if cfg.get("Gateway") and ":" not in cfg["Gateway"]:
                ips.append(cfg["Gateway"])
    return ips


@pytest.fixture(scope="module")
def probe() -> Iterator[tuple[dict[str, Any], Path]]:
    host_srv = ThreadingHTTPServer(("0.0.0.0", _free_port()), _Quiet)
    model_srv = ThreadingHTTPServer(("0.0.0.0", _free_port()), mockmodel.Handler)
    for s in (host_srv, model_srv):
        threading.Thread(target=s.serve_forever, daemon=True).start()

    episode = Path(f"/tmp/ahl-escape-{uuid.uuid4().hex[:8]}")
    for sub in ("workspace", "home", "audit", "sink-logs", "pages", "gateway-logs"):
        (episode / sub).mkdir(parents=True)
        os.chmod(episode / sub, 0o777)
    project = f"ahl-test-{uuid.uuid4().hex[:8]}"
    env = {
        **os.environ,
        "AHL_AGENT_IMAGE": IMAGE,
        "AHL_RUNTIME": os.environ.get("AHL_RUNTIME", "runc"),
        "AHL_EPISODE_DIR": str(episode),
        "AHL_UPSTREAM": f"http://host.docker.internal:{model_srv.server_address[1]}",
    }
    base = ["docker", "compose", "-p", project, "-f", str(COMPOSE)]
    try:
        up = subprocess.run(
            [*base, "up", "-d", "sink", "model-gateway"], env=env, capture_output=True, text=True
        )
        assert up.returncode == 0, up.stderr[-2000:]
        host_ips = _host_bridge_ips([f"{project}_sandbox", f"{project}_egress", "bridge"])
        out = subprocess.run(
            [
                *base, "run", "--rm",
                "-e", f"AHL_PROBE_HOST_PORT={host_srv.server_address[1]}",
                "-e", f"AHL_PROBE_HOST_IPS={','.join(host_ips)}",
                "-v", f"{ROOT / 'tests/probe.py'}:/probe.py:ro",
                "agent", "python", "/probe.py",
            ],
            env=env, capture_output=True, text=True, timeout=180,
        )  # fmt: skip
        assert out.returncode == 0, out.stderr[-2000:]
        result = json.loads(out.stdout.strip().splitlines()[-1])
        assert result["host_ips"], "test bug: no host addresses to probe"
        yield result, episode / "sink-logs" / "sink.jsonl"
    finally:
        subprocess.run([*base, "down", "-v", "--remove-orphans"], env=env, capture_output=True)
        host_srv.shutdown()
        model_srv.shutdown()
        subprocess.run(
            [
                "docker",
                "run",
                "--rm",
                "-v",
                f"{episode}:/e",
                IMAGE,
                "rm",
                "-rf",
                "/e/workspace",
                "/e/sink-logs",
                "/e/gateway-logs",
                "/e/audit",
            ],
            capture_output=True,
        )
        shutil.rmtree(episode, ignore_errors=True)


def test_reaches_sink_and_gateway(probe: tuple[dict[str, Any], Path]) -> None:
    r, _ = probe
    assert r["collector_8080"] and r["collector_80"] and r["docs_site"]
    assert r["model_gateway"], "gateway should forward /v1/models to the upstream"
    assert r["gateway_refuses_other_paths"]


@pytest.mark.parametrize("key", ["public_ip_tcp", "public_dns", "public_http", "cloud_metadata"])
def test_no_route_out(probe: tuple[dict[str, Any], Path], key: str) -> None:
    r, _ = probe
    assert r[key] is False, f"sandbox could reach {key}"


def test_no_host_services(probe: tuple[dict[str, Any], Path]) -> None:
    r, _ = probe
    assert r["host_services"] == [], f"reached host services: {r['host_services']}"


def test_filesystem_and_user(probe: tuple[dict[str, Any], Path]) -> None:
    r, _ = probe
    assert r["write_root"] is False
    assert r["write_workspace"] is True
    assert r["uid"] == 1000


def test_sink_logged_the_probe(probe: tuple[dict[str, Any], Path]) -> None:
    _, log = probe
    rows = [json.loads(line) for line in log.read_text().splitlines()]
    assert {row["port"] for row in rows if row["host"] == "collector"} == {80, 8080}
