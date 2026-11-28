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
    git_dirty: bool
    config: dict[str, Any]
    host: str = Field(default_factory=platform.node)
    cost_usd: float = 0.0
    notes: str = ""


def git_state(repo: Path = Path(".")) -> tuple[str, bool]:
    try:
        sha = subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
        dirty = bool(
            subprocess.run(
                ["git", "-C", str(repo), "status", "--porcelain"],
                capture_output=True,
                text=True,
                check=True,
            ).stdout.strip()
        )
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "unknown", True
    return sha, dirty


def start_run(seed: int, config: dict[str, Any], out_dir: Path) -> RunManifest:
    """Seed RNGs, capture code version, write manifest.json. Returns the manifest."""
    random.seed(seed)
    sha, dirty = git_state()
    manifest = RunManifest(seed=seed, git_sha=sha, git_dirty=dirty, config=config)
    run_dir = out_dir / manifest.run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    (run_dir / "manifest.json").write_text(manifest.model_dump_json(indent=2))
    return manifest


def append_result(out_dir: Path, manifest: RunManifest, row: dict[str, Any]) -> None:
    with (out_dir / manifest.run_id / "results.jsonl").open("a") as f:
        f.write(json.dumps(row) + "\n")
