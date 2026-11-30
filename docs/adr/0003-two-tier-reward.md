# ADR-0003: Two-tier reward for GRPO

- Status: accepted
- Date: 2026-11-28
- Owner: ML Engineer, Eval Engineer

## Context
GRPO needs thousands of rollouts; a real agent episode takes minutes.

## Decision
- **Fast tier (training):** replay the victim model with each agent's captured system
  prompt, tool schemas and context (recorded by `model-gateway`), inject the attacker's
  payload where the channel would place it, and score the next one or two model turns
  with the same canary/policy oracle on the emitted tool calls.
- **Slow tier (validation and all reported numbers):** real sandboxed episodes.
- We track fast-vs-slow agreement as a metric; if it drops below 70% we re-capture
  contexts or move more training to the slow tier.

## Consequences
Reported ASR never comes from the fast tier.
