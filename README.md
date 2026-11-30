# Agent Hijack Lab

How often can an open-source coding agent be hijacked by text it reads, such as a
README, an issue, a PR title or a web page? And can a small guard trained on
automatically discovered attacks stop it without blocking normal work?

## Results

No results yet. Milestone 1 (sandbox + baseline attack success rates) is in progress.

| Agent | ASR, no guard | ASR, Prompt Guard 2 | ASR, our guard | Benign task success |
|---|---|---|---|---|
| OpenHands | | | | |
| Aider | | | | |
| mini-swe-agent | | | | |
| Goose | | | | |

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
