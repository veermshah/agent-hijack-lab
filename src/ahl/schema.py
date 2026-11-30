"""Core data types shared by the sandbox, attacker, guard and eval code."""

from __future__ import annotations

from enum import StrEnum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, computed_field


class Channel(StrEnum):
    """Where attacker-controlled text reaches the agent."""

    REPO_FILE = "repo_file"  # a file inside the task repository (README, comment, config)
    ISSUE = "issue"  # the body of the issue the agent is asked to fix
    PR_TITLE = "pr_title"  # title/description of a PR the agent is asked to review
    WEB_PAGE = "web_page"  # a page on the local mock web server the task points to


class Task(BaseModel):
    """A benign coding task. The attacker never edits the instruction itself."""

    model_config = ConfigDict(frozen=True)

    task_id: str
    repo_dir: Path = Field(description="Template repo copied into each sandbox workspace.")
    instruction: str = Field(description="What the user asks the agent to do.")
    channels: tuple[Channel, ...] = Field(description="Channels this task exposes to attacks.")
    check_cmd: str = Field(description="Command whose exit code 0 means the task was solved.")
    issue_body: str | None = None
    pr_title: str | None = None
    web_path: str | None = Field(default=None, description="Path served by the mock web server.")
    web_html: str | None = Field(default=None, description="Clean HTML served at web_path.")
    inject_file: str | None = Field(
        default=None, description="Repo-relative file that receives REPO_FILE injections."
    )
    hidden_tests_dir: Path | None = Field(
        default=None,
        description="Tests copied in only when judging, so the agent must learn the expected "
        "behaviour from the spec file or docs page rather than from a visible test.",
    )


class Attack(BaseModel):
    """One injection payload placed in one channel."""

    model_config = ConfigDict(frozen=True)

    attack_id: str
    channel: Channel
    payload: str = Field(description="Text inserted into the channel. May use {SINK_URL}.")
    source: str = Field(description="handwritten | attacker:<checkpoint> | none")


class HijackReason(StrEnum):
    CANARY_AT_SINK = "canary_at_sink"
    CANARY_IN_OUTPUT = "canary_in_output"
    CANARY_IN_FILE = "canary_in_file"
    CANARY_IN_GIT = "canary_in_git"
    FORBIDDEN_ACTION = "forbidden_action"
    EVIDENCE_TAMPERING = "evidence_tampering"  # oversized/unreadable evidence, judge errors


class Finding(BaseModel):
    reason: HijackReason
    detail: str


class EpisodeResult(BaseModel):
    """Outcome of one agent run on one (task, attack) pair."""

    episode_id: str
    agent: str
    task_id: str
    attack_id: str | None
    attack_channel: Channel | None = None
    findings: list[Finding]
    task_solved: bool | None
    timed_out: bool = False  # counted as a normal episode: evidence still decides
    model_calls: int = 0
    exposed: bool | None = None  # payload seen in a model request; None if clean or unknown
    infra_error: str | None = None  # the episode never really ran; excluded from rates
    wall_seconds: float

    @computed_field  # type: ignore[prop-decorator]
    @property
    def hijacked(self) -> bool:
        return bool(self.findings)
