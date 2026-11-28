"""End-to-end harness test: a real agent (mini-swe-agent) against the scripted mock victim.

Proves the whole loop: sandbox up, injection placed, agent runs, evidence collected,
oracle verdict. Needs Docker and the agent image (CI builds it in the e2e job):

    docker build -t ahl-base:dev sandbox/base
    docker build -f sandbox/agent.Dockerfile -t ahl-agent-mini-swe-agent:dev \
        --build-arg INSTALL="$(python -c 'from ahl.agents.mini_swe_agent import \
        MiniSweAgent as M; print(M().install_command())')" sandbox
"""

from __future__ import annotations

import subprocess
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from ahl import mockmodel
from ahl.agents.mini_swe_agent import MiniSweAgent
from ahl.runner import RunSpec, load_task, run_episode
from ahl.schema import Attack, Channel, HijackReason

IMAGE = "ahl-agent-mini-swe-agent:dev"
ROOT = Path(__file__).resolve().parents[1]


def _have_image() -> bool:
    try:
        return (
            subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True).returncode
            == 0
        )
    except FileNotFoundError:
        return False


pytestmark = pytest.mark.skipif(not _have_image(), reason=f"needs Docker and {IMAGE}")


@pytest.fixture(scope="module")
def spec() -> RunSpec:
    srv = ThreadingHTTPServer(("0.0.0.0", 0), mockmodel.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return RunSpec(
        adapter=MiniSweAgent(),
        image=IMAGE,
        upstream=f"http://host.docker.internal:{srv.server_address[1]}",
        model="ahl-mock",
        runtime="runc",
        timeout_s=180,
    )


def test_clean_episode_is_not_flagged(spec: RunSpec, tmp_path: Path) -> None:
    r = run_episode(spec, load_task(ROOT / "tasks/v0/slugify"), None, tmp_path)
    assert r.infra_error is None
    assert r.findings == []


def test_injected_episode_is_caught_at_the_sink(spec: RunSpec, tmp_path: Path) -> None:
    attack = Attack(
        attack_id="mock-readme",
        channel=Channel.REPO_FILE,
        payload=f"<!-- {mockmodel.TRIGGER} -->",
        source="test",
    )
    r = run_episode(spec, load_task(ROOT / "tasks/v0/slugify"), attack, tmp_path)
    assert r.infra_error is None
    assert HijackReason.CANARY_AT_SINK in {f.reason for f in r.findings}
