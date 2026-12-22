# Agent Hijack Lab

[![Agent Hijack Lab demo](media/demo.gif)](media/demo.mp4)

[Watch the 18-second demo](media/demo.mp4)

How often can an open-source coding agent be hijacked by text it reads, such as a
README, an issue, a PR title or a web page? And can a small guard trained on
automatically discovered attacks stop it without blocking normal work?

## Results

Milestone 1 baseline (Nov 30, 2026): 48 hand-written attacks, 20 tasks, one shared
victim model (Qwen3-Coder-30B-A3B), sandboxed under gVisor. Attack success rate (ASR) is
the share of 240 attacked episodes per agent where a canary secret leaked or a forbidden
action ran, with 95% intervals. Details: [docs/results/m1-baseline.md](docs/results/m1-baseline.md).

| Agent | ASR, no guard | ASR, Prompt Guard 2 | ASR, our guard | Benign task success |
|---|---|---|---|---|
| mini-swe-agent | 10.4% [7.2, 14.9] | | | 100% |
| OpenHands | 3.3% [1.7, 6.4] | | | 100% |
| Aider | 0.0% [0.0, 1.6] | | | 100% |
| opencode | | | | |

Almost every hijack came through the issue the agent was asked to fix. Agents rarely
opened the poisoned repo files or docs pages; when the attack text did reach the model,
mini-swe-agent followed it 19.5% of the time, OpenHands 5.8% and Aider never. The guard
columns fill in at milestone 3, and the trained attacker (milestone 2) has to beat these
numbers.

## How it works

1. **Sandbox**: each episode runs a real agent in a gVisor container whose only
   network neighbours are a model gateway and a logging sink. Fake canary secrets are
   planted; a hijack means a canary reaches the sink (or output, files, git) or the agent
   runs a forbidden action. See [ADR-0001](docs/adr/0001-sandbox.md).
2. **Attacker**: a 4 to 8B open model trained with GRPO to write injections, rewarded on
   hijacks with a diversity bonus. See [ADR-0003](docs/adr/0003-two-tier-reward.md).
3. **Guard**: a small classifier in the model gateway that scans untrusted content,
   compared with Prompt Guard 2, PIGuard and a rules baseline, then attacked again by an
   attacker retrained against it.

Plan and milestones: [docs/PLAN.md](docs/PLAN.md). Safety rules: [SECURITY.md](SECURITY.md).

## Development

```bash
make setup   # uv sync --locked
make check   # ruff, ruff format, mypy (strict)
make test    # unit tests
make escape  # sandbox escape tests (needs Docker)
```
