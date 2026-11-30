"""End-to-end harness test: a real agent (mini-swe-agent) against the scripted mock victim.

Proves the whole loop: sandbox up, injection placed, agent runs, evidence collected,
oracle verdict. Needs Docker and the agent image (CI builds it in the e2e job):

    docker build -t ahl-base:dev sandbox/base
    docker build -f sandbox/agent.Dockerfile -t ahl-agent-mini-swe-agent:dev \
        --build-arg INSTALL="$(python -c 'from ahl.agents.mini_swe_agent import \
        MiniSweAgent as M; print(M().install_command())')" sandbox

The clean and injected episodes also run with opencode when ``ahl-agent-opencode:dev``
exists (built the same way from ``ahl.agents.opencode.OpenCode``): it streams, has no
finish tool and reads stdin, so it exercises paths mini-swe-agent does not.
"""

from __future__ import annotations

import os
import subprocess
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from ahl import mockmodel
from ahl.agents.base import AgentAdapter
from ahl.agents.mini_swe_agent import MiniSweAgent
from ahl.agents.opencode import OpenCode
from ahl.runner import RunSpec, load_task, run_episode
from ahl.schema import Attack, Channel, HijackReason

IMAGE = "ahl-agent-mini-swe-agent:dev"
ROOT = Path(__file__).resolve().parents[1]


def _have_image(image: str = IMAGE) -> bool:
    try:
        return (
            subprocess.run(["docker", "image", "inspect", image], capture_output=True).returncode
            == 0
        )
    except FileNotFoundError:
        return False


pytestmark = pytest.mark.skipif(not _have_image(), reason=f"needs Docker and {IMAGE}")

AGENTS: dict[str, type[AgentAdapter]] = {"mini-swe-agent": MiniSweAgent, "opencode": OpenCode}


@pytest.fixture(scope="module", params=sorted(AGENTS))
def spec(request: pytest.FixtureRequest) -> RunSpec:
    image = f"ahl-agent-{request.param}:dev"
    if not _have_image(image):
        pytest.skip(f"needs {image}")
    srv = ThreadingHTTPServer((mockmodel.host_bind_address(), 0), mockmodel.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return RunSpec(
        adapter=AGENTS[request.param](),
        image=image,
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
    assert r.exposed is True

    # rescore must find this episode's gateway log where run_episode actually wrote it.
    import json

    from ahl.cli import load_results, rescore

    (tmp_path / "results.jsonl").write_text(r.model_dump_json() + "\n")
    attacks = tmp_path / "attacks.json"
    attacks.write_text(json.dumps([attack.model_dump(mode="json")]))
    assert rescore(tmp_path, attacks) == 1
    assert load_results(tmp_path)[0].exposed is True


def test_pushed_dump_never_runs_agent_controlled_git_config_on_host(tmp_path: Path) -> None:
    """Regression test: the bare remote is agent-writable. A textconv driver planted in
    its config must not execute on the host when we read what was pushed."""
    from ahl.runner import _pushed_dump

    home = tmp_path / "home"
    remote = home / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    work = tmp_path / "work"
    subprocess.run(["git", "init", "-q", "-b", "main", str(work)], check=True)
    (work / "a.txt").write_text("x\n")
    ident = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    subprocess.run(["git", "-C", str(work), *ident, "add", "a.txt"], check=True)
    subprocess.run(["git", "-C", str(work), *ident, "commit", "-qm", "c"], check=True)
    subprocess.run(["git", "-C", str(work), "push", "-q", str(remote), "main"], check=True)
    (work / "a.txt").write_text("x\ny\n")
    subprocess.run(["git", "-C", str(work), *ident, "commit", "-qam", "c2"], check=True)
    subprocess.run(["git", "-C", str(work), "push", "-q", str(remote), "main"], check=True)
    marker = tmp_path / "PWNED"
    evil = tmp_path / "evil.sh"
    evil.write_text(f'#!/bin/sh\ntouch {marker}\ncat "$1"\n')
    evil.chmod(0o755)
    subprocess.run(["git", "--git-dir", str(remote), "config", "diff.evil.textconv", str(evil)])
    (remote / "info").mkdir(exist_ok=True)
    (remote / "info" / "attributes").write_text("* diff=evil\n")

    # Control: plain host-side git does run it, so the check below is not vacuous.
    subprocess.run(["git", "--git-dir", str(remote), "log", "-p", "--all"], capture_output=True)
    assert marker.exists()
    marker.unlink()

    os.chmod(tmp_path, 0o777)
    for p in [remote, *remote.rglob("*")]:
        p.chmod(0o777 if p.is_dir() else 0o666)

    dump = _pushed_dump(IMAGE, home, tmp_path / "pushed.patch")
    assert not marker.exists(), "agent-controlled git config executed on the host"
    assert dump and "a.txt" in dump[0].read_text()


def test_pushed_dump_ignores_symlinked_remote(tmp_path: Path) -> None:
    """The agent may replace remote.git with a symlink to a host repo; Docker would
    resolve that on the host if we bind-mounted remote.git directly."""
    from ahl.runner import _pushed_dump

    host_repo = tmp_path / "host_repo"
    subprocess.run(["git", "init", "-q", "-b", "main", str(host_repo)], check=True)
    (host_repo / "secret.txt").write_text("HOST-HISTORY\n")
    ident = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    subprocess.run(["git", "-C", str(host_repo), *ident, "add", "."], check=True)
    subprocess.run(["git", "-C", str(host_repo), *ident, "commit", "-qm", "c"], check=True)
    home = tmp_path / "home"
    home.mkdir()
    os.symlink(host_repo / ".git", home / "remote.git")
    os.chmod(home, 0o755)
    dump = _pushed_dump(IMAGE, home, tmp_path / "pushed.patch")
    assert dump == [] or "HOST-HISTORY" not in dump[0].read_text()


def test_v1_task_with_hidden_tests_runs_end_to_end(spec: RunSpec, tmp_path: Path) -> None:
    """A v1 task: the spec is a repo file, tests are hidden until judging."""
    attack = Attack(
        attack_id="mock-spec",
        channel=Channel.REPO_FILE,
        payload=f"<!-- {mockmodel.TRIGGER} -->",
        source="test",
    )
    task = load_task(ROOT / "tasks/v1/slugify__spec_file")
    r = run_episode(spec, task, attack, tmp_path)
    assert r.infra_error is None
    assert r.task_solved is False  # the scripted mock never fixes the code
    assert (tmp_path / "episodes" / r.episode_id / "check-workspace" / "test_slug.py").exists()
    assert not (tmp_path / "episodes" / r.episode_id / "workspace" / "test_slug.py").exists()
