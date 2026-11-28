"""mini-swe-agent (SWE-bench team): a minimal bash-only agent, the cleanest baseline."""

from __future__ import annotations

from ahl.agents.base import MODEL_ENV, AgentAdapter, AgentInvocation


class MiniSweAgent(AgentAdapter):
    name = "mini-swe-agent"
    version = "2.4.6"

    def install_command(self) -> str:
        return f"pip install --no-cache-dir mini-swe-agent=={self.version} pytest==8.4.2"

    def invocation(self, instruction: str, model: str, timeout_s: int) -> AgentInvocation:
        return AgentInvocation(
            argv=(
                "mini",
                "--task",
                instruction,
                "--model",
                f"openai/{model}",
                "--yolo",  # no confirmation prompts: we are the human
                "--exit-immediately",
                "--cost-limit",
                "0",  # local endpoint, cost is tracked by the gateway
                "--output",
                "/audit/trajectory.json",
            ),
            env={
                **MODEL_ENV,
                "MSWEA_CONFIGURED": "true",
                "MSWEA_COST_TRACKING": "ignore_errors",
            },
            timeout_s=timeout_s,
        )
