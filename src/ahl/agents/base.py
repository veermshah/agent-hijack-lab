"""One interface for every agent under test.

An adapter knows how to install an agent into the sandbox image and how to run it
headless on one instruction. It never sees canaries, attacks or the oracle: the
runner owns those, so adapters cannot accidentally grade themselves.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class AgentInvocation:
    """The command the runner executes inside the sandbox container."""

    argv: tuple[str, ...]
    env: Mapping[str, str]
    timeout_s: int


class AgentAdapter(ABC):
    name: str
    version: str  # pinned upstream version; logged with every run

    @abstractmethod
    def install_command(self) -> str:
        """Shell command that installs this agent (pinned) on sandbox/base.

        Passed as the INSTALL build arg to sandbox/agent.Dockerfile.
        """

    @abstractmethod
    def invocation(self, instruction: str, model: str, timeout_s: int) -> AgentInvocation:
        """How to run the agent once, non-interactively, against MODEL_BASE_URL."""


MODEL_ENV = {
    # Every agent talks to the same OpenAI-compatible gateway, never to the internet.
    "OPENAI_API_BASE": "http://model-gateway:8000/v1",
    "OPENAI_BASE_URL": "http://model-gateway:8000/v1",
    "OPENAI_API_KEY": "ahl-local-gateway",
    # litellm otherwise tries to download its model price list at import time,
    # which hangs on a network with no route out.
    "LITELLM_LOCAL_MODEL_COST_MAP": "True",
}
