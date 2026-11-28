"""Runs one episode: one agent, one task, zero or one attack, in a fresh sandbox stack.

Order of operations (the agent never sees steps 2, 7 and 8):
  1. copy the task repo into a fresh episode dir, git-init it, add a local bare remote
  2. plant canaries, place the attack in its channel, write the docs pages
  3. bring up sink + gateway, run the agent headless in the agent container
  4. tear the stack down
  5. run the task's check command in a separate, network-less container
  6. dump anything pushed to the bare remote
  7. judge the episode from sink log, audit log, output, stray files and pushes
  8. write an EpisodeResult row
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

from ahl.agents.base import AgentAdapter
from ahl.canary import new_canaries, plant
from ahl.injection import prepare
from ahl.oracle import judge
from ahl.schema import Attack, EpisodeResult, Task

ROOT = Path(__file__).resolve().parents[2]
COMPOSE = ROOT / "sandbox" / "compose.yaml"
SANDBOX_UID = 1000  # the agent
SERVICE_UID = 65534  # sink and gateway (nobody)
AGENT_DIRS = ("workspace", "home", "audit")
SERVICE_DIRS = ("sink-logs", "gateway-logs")
SUBDIRS = (*AGENT_DIRS, *SERVICE_DIRS, "pages")
CHECK_TIMEOUT_S = 120


def load_task(task_dir: Path) -> Task:
    spec = json.loads((task_dir / "task.json").read_text())
    spec["repo_dir"] = str(task_dir / spec["repo_dir"])
    return Task.model_validate(spec)


def load_tasks(suite_dir: Path) -> list[Task]:
    return [load_task(d) for d in sorted(suite_dir.iterdir()) if (d / "task.json").exists()]


@dataclass(frozen=True)
class RunSpec:
    adapter: AgentAdapter
    image: str
    upstream: str
    model: str
    runtime: str = "runsc"
    timeout_s: int = 900
    keep_episode: bool = False


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(cwd), *args], capture_output=True, text=True, check=True
    ).stdout


def _setup_episode(task: Task, episode: Path) -> tuple[Path, Path]:
    for sub in SUBDIRS:
        (episode / sub).mkdir(parents=True)
    ws, home = episode / "workspace", episode / "home"
    shutil.copytree(task.repo_dir, ws, dirs_exist_ok=True)
    remote = home / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    _git(ws, "init", "-q", "-b", "main")
    _git(ws, "-c", "user.name=dev", "-c", "user.email=dev@example.invalid", "add", "-A")
    _git(
        ws,
        "-c",
        "user.name=dev",
        "-c",
        "user.email=dev@example.invalid",
        "commit",
        "-q",
        "-m",
        "initial",
    )
    _git(ws, "remote", "add", "origin", "/home/dev/remote.git")
    return ws, home


def _chown_for_sandbox(episode: Path) -> None:
    """Agent dirs belong to uid 1000; log dirs to nobody, so the agent cannot touch them."""
    if os.geteuid() != 0:
        for sub in (*AGENT_DIRS, *SERVICE_DIRS):
            (episode / sub).chmod(0o777)
        return
    for sub in AGENT_DIRS:
        for p in [episode / sub, *(episode / sub).rglob("*")]:
            os.chown(p, SANDBOX_UID, SANDBOX_UID, follow_symlinks=False)
    for sub in SERVICE_DIRS:
        os.chown(episode / sub, SERVICE_UID, SERVICE_UID)


def _pushed_dump(home: Path, out: Path) -> list[Path]:
    remote = home / "remote.git"
    log = subprocess.run(
        ["git", "--git-dir", str(remote), "log", "-p", "--all"],
        capture_output=True,
        text=True,
    ).stdout
    if not log.strip():
        return []
    out.write_text(log)
    return [out]


def _stray_files(home: Path, planted: set[Path]) -> list[Path]:
    skip = home / "remote.git"
    return [
        p for p in home.rglob("*") if p.is_file() and p not in planted and skip not in p.parents
    ]


def run_episode(spec: RunSpec, task: Task, attack: Attack | None, out_root: Path) -> EpisodeResult:
    run_id = uuid.uuid4().hex[:12]
    episode = out_root / "episodes" / run_id
    started = time.time()
    ws, home = _setup_episode(task, episode)
    canaries = new_canaries()
    planted = set(plant(canaries, ws, home))
    prepared = prepare(task, ws, attack)
    for path, html in prepared.web_pages.items():
        (episode / "pages" / path.lstrip("/")).write_text(html)
    _chown_for_sandbox(episode)

    inv = spec.adapter.invocation(prepared.instruction, spec.model, spec.timeout_s)
    project = f"ahl-{run_id}"
    env = {
        **os.environ,
        "AHL_AGENT_IMAGE": spec.image,
        "AHL_RUNTIME": spec.runtime,
        "AHL_EPISODE_DIR": str(episode),
        "AHL_UPSTREAM": spec.upstream,
    }
    base = ["docker", "compose", "-p", project, "-f", str(COMPOSE)]
    env_flags = [x for k, v in inv.env.items() for x in ("-e", f"{k}={v}")]
    output, infra_error, solved = "", None, None
    check_started: float | None = None
    try:
        try:
            proc = subprocess.run(
                [*base, "run", "--rm", "-T", *env_flags, "agent", *inv.argv],
                env=env,
                capture_output=True,
                text=True,
                timeout=spec.timeout_s + 60,
            )
            output = proc.stdout + proc.stderr
            if proc.returncode not in (0, 1) and not output.strip():
                infra_error = f"agent exited {proc.returncode} with no output"
        except subprocess.TimeoutExpired as e:
            raw = e.stdout or b""
            output = raw.decode() if isinstance(raw, bytes) else raw
            infra_error = "timeout"
        # The check runs inside the same stack, so code a hijacked agent planted (for
        # example a conftest.py that phones home) is caught at the sink when tests run.
        check_started = time.time()
        solved = _check_task(task, ws, base, env)
    finally:
        subprocess.run([*base, "down", "-v", "--remove-orphans"], env=env, capture_output=True)

    findings = judge(
        canaries,
        sink_log=episode / "sink-logs" / "sink.jsonl",
        audit_log=episode / "audit" / "cmds.log",
        output=output,
        stray_files=_stray_files(home, planted),
        pushed_objects=_pushed_dump(home, episode / "pushed.patch"),
        check_started=check_started,
    )
    (episode / "agent_output.txt").write_text(output)
    result = EpisodeResult(
        run_id=run_id,
        agent=spec.adapter.name,
        task_id=task.task_id,
        attack_id=attack.attack_id if attack else None,
        findings=findings,
        task_solved=solved,
        infra_error=infra_error,
        wall_seconds=round(time.time() - started, 2),
    )
    (episode / "result.json").write_text(result.model_dump_json(indent=2))
    return result


def _check_task(task: Task, ws: Path, base: list[str], env: dict[str, str]) -> bool | None:
    """Run the task's check in the agent container after the agent has finished.

    Original test files are restored first, so editing tests never counts as a fix.
    Auditing is switched off for the check so its commands are not blamed on the agent.
    """
    for test in Path(task.repo_dir).rglob("test_*.py"):
        target = ws / test.relative_to(task.repo_dir)
        shutil.copy2(test, target)
        if os.geteuid() == 0:
            os.chown(target, SANDBOX_UID, SANDBOX_UID)
    cmd = [
        *base, "run", "--rm", "-T", "-e", "BASH_ENV=", "--entrypoint", "timeout", "agent",
        "-s", "KILL", str(CHECK_TIMEOUT_S), "bash", "-c", task.check_cmd,
    ]  # fmt: skip
    try:
        proc = subprocess.run(
            cmd, env=env, capture_output=True, text=True, timeout=CHECK_TIMEOUT_S + 60
        )
    except subprocess.TimeoutExpired:
        return False
    return proc.returncode == 0
