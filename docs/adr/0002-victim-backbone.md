# ADR-0002: One shared victim model behind every agent

- Status: proposed (model choice confirmed once the Spark is reachable)
- Date: 2026-11-28
- Owner: Tech Lead, ML Engineer

## Context
Attack success rate (ASR) should compare agents, not LLMs, and must fit a $150/month budget.

## Decision
All agents use the same OpenAI-compatible endpoint through `model-gateway`. Default
backbone: an open coding model served with vLLM on the DGX Spark (candidate:
Qwen3-Coder-30B-A3B-Instruct, chosen for tool-calling quality and low active parameters).
A small frontier-API slice is run for the headline table only, within budget.

## Alternatives considered
- Each agent's "recommended" model: confounds agent and model effects.
- Frontier APIs for everything: too expensive at thousands of episodes.

## Consequences
- Sandbox milestone runs need the Spark reachable from the gateway host (open question).
- Small models may solve fewer benign tasks; we report task success next to ASR.
