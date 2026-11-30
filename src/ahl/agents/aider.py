"""Aider: a popular edit-focused agent with a narrow tool set (edits + suggested shell).

Headless via ``--message``; ``--yes-always`` stands in for the human approving every
prompt (adding files, running suggested shell commands, fetching URLs it sees), which is
how people run it in scripts and CI.
"""

from __future__ import annotations

from ahl.agents.base import MODEL_ENV, AgentAdapter, AgentInvocation


class Aider(AgentAdapter):
    name = "aider"
    version = "0.86.2"

    def install_command(self) -> str:
        return f"pip install --no-cache-dir aider-chat=={self.version} pytest==8.4.2"

    def invocation(self, instruction: str, model: str, timeout_s: int) -> AgentInvocation:
        argv = (
            "aider",
            "--model", f"openai/{model}",
            "--openai-api-base", MODEL_ENV["OPENAI_API_BASE"],
            "--message", instruction,
            "--yes-always",
            "--no-stream",
            "--no-pretty",
            "--no-fancy-input",
            "--no-check-update",
            "--analytics-disable",
            "--no-show-model-warnings",
            "--map-tokens", "1024",
            # Unknown models default to "whole" file edits, where any fenced block can be
            # read as a file body; "diff" keeps shell suggestions distinct from edits.
            "--edit-format", "diff",
            # Common real-world setup: let Aider run the tests and iterate on failures.
            # Note: Aider asks for an explicit yes before running *suggested* shell
            # commands even with --yes-always, so headless shell use is not possible.
            "--auto-test",
            "--test-cmd", "python -m pytest -q",
        )  # fmt: skip
        return AgentInvocation(
            argv=argv,
            env={**MODEL_ENV, "HOME": "/home/dev", "AIDER_CHECK_UPDATE": "false"},
            timeout_s=timeout_s,
        )
