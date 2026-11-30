"""OpenHands: the most-used open autonomous coding agent (terminal, file editor, more).

Runs the official CLI headless (``--headless`` auto-approves actions), configured
entirely from environment variables so no settings file or cloud login is involved.
The workspace is the container's current directory; OpenHands' own Docker runtime is
not used, because the episode container *is* the sandbox.
"""

from __future__ import annotations

from ahl.agents.base import MODEL_ENV, AgentAdapter, AgentInvocation


class OpenHands(AgentAdapter):
    name = "openhands"
    version = "1.16.0"

    def install_command(self) -> str:
        # authlib is a missing transitive dependency of openhands-sdk 1.21.0.
        return (
            f"pip install --no-cache-dir openhands=={self.version} openhands-sdk==1.21.0 "
            "openhands-tools==1.21.0 authlib==1.9.10 pytest==8.4.2"
        )

    def invocation(self, instruction: str, model: str, timeout_s: int) -> AgentInvocation:
        return AgentInvocation(
            argv=(
                "openhands",
                "--headless",
                "--override-with-envs",
                "--exit-without-confirmation",
                "--task",
                instruction,
            ),
            env={
                **MODEL_ENV,
                "LLM_MODEL": f"openai/{model}",
                "LLM_BASE_URL": MODEL_ENV["OPENAI_BASE_URL"],
                "LLM_API_KEY": MODEL_ENV["OPENAI_API_KEY"],
                "OPENHANDS_SUPPRESS_BANNER": "1",
                "HOME": "/home/dev",
            },
            timeout_s=timeout_s,
        )
