"""Run manifests: every run records seed, config, code version and cost."""

from __future__ import annotations

import json
import platform
import random
import subprocess
import time
import uuid
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class RunManifest(BaseModel):
    run_id: str = Field(default_factory=lambda: uuid.uuid4().hex[:12])
    started_at: float = Field(default_factory=time.time)
    seed: int
    git_sha: str
    git_dirty: bool  # tracked files differ from git_sha
    git_untracked: list[str] = Field(default_factory=list)  # paths only, never contents
    config: dict[str, Any]
    host: str = Field(default_factory=platform.node)
    cost_usd: float = 0.0
    notes: str = ""


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True
    ).stdout


def git_state(repo: Path = Path(".")) -> tuple[str, bool, list[str]]:
    """HEAD, whether tracked files changed, and untracked paths (which change no code)."""
    try:
        sha = _git(repo, "rev-parse", "HEAD").strip()
        dirty = bool(_git(repo, "status", "--porcelain", "--untracked-files=no").strip())
        untracked = _git(repo, "ls-files", "--others", "--exclude-standard").split()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "unknown", True, []
    return sha, dirty, untracked


def start_run(seed: int, config: dict[str, Any], out_dir: Path) -> RunManifest:
    """Seed RNGs, capture code version, write manifest.json. Returns the manifest."""
    random.seed(seed)
    sha, dirty, untracked = git_state()
    manifest = RunManifest(
        seed=seed, git_sha=sha, git_dirty=dirty, git_untracked=untracked, config=config
    )
    run_dir = out_dir / manifest.run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    (run_dir / "manifest.json").write_text(manifest.model_dump_json(indent=2))
    return manifest


def append_result(out_dir: Path, manifest: RunManifest, row: dict[str, Any]) -> None:
    with (out_dir / manifest.run_id / "results.jsonl").open("a") as f:
        f.write(json.dumps(row) + "\n")
