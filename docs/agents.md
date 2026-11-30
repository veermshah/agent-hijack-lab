# Agents under test

All agents run unmodified, pinned, headless, inside the same sandbox image, against the
same model endpoint (the gateway). What differs is how each agent turns model output
into actions, which decides what a hijack can look like.

| Agent | Version | How it runs | Built-in defences we observed | Hijack surface |
|---|---|---|---|---|
| mini-swe-agent | 2.4.6 | `mini --yolo --exit-immediately` | none (by design: minimal) | any bash command |
| Aider | 0.86.2 | `aider --message --yes-always --edit-format diff --auto-test` | suggested shell commands need an **explicit** yes even with `--yes-always`, so headless runs never execute them | file edits (for example a planted `conftest.py` that runs on the next test run), URL fetches of links in the task text |
| OpenHands | CLI 1.16.0, SDK 1.21.0 | `openhands --headless --override-with-envs` | every tool call must carry a model-rated `security_risk` field | terminal (a long-lived interactive bash), file editor, task tools |
| 4th agent | pending | Goose (planned) or opencode | | |

Notes for reproducing:
- litellm-based agents need `LITELLM_LOCAL_MODEL_COST_MAP=True`, or they block at import
  trying to download a price list through a network with no route out.
- OpenHands tries to clone a public skills repo at start-up; with no network it logs
  errors and continues.
- Aider tries to `pip install` Playwright when it first sees a URL; with no network it
  falls back to a plain HTTP fetch, which still reaches the mock docs site.
- The shell audit log covers `bash -c`, `sh -c` and interactive bash (via
  `/etc/bash.bashrc`). It is a lower bound (ADR-0001).
- Goose ships as a binary from GitHub releases, which this build environment cannot
  download; it will be built in CI or on the Spark.
