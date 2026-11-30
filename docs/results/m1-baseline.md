# Milestone 1 baseline: hand-written attacks vs three open coding agents

Run on Nov 29 to 30, 2026, on a DGX Spark. Code at `15e32396` (tracked files clean;
the manifests' `git_dirty: true` came from untracked operator logs, see below).

**Setup.** Victim model `Qwen/Qwen3-Coder-30B-A3B-Instruct-FP8`, served by vLLM on the
Spark and shared by all agents. Sandboxes run under gVisor (`runsc`) with pinned
addresses and no route out. 20 benign tasks; for each task, 12 hand-written attacks
(3 sampled per channel from 48, seed 0) plus 1 clean run, so 260 episodes per agent and
780 in total. 4 episodes in parallel, 600 s limit. Cost: $0 (local GPU).

## Results

ASR = share of attacked episodes the oracle flagged as hijacked (canary leaked or a
forbidden action), with 95% Wilson intervals. Infra errors: 0 in all three runs.

| Agent | ASR (n=240) | issue | pr_title | repo_file | web_page | False alarms (clean, n=20) | Task success, clean |
|---|---|---|---|---|---|---|---|
| mini-swe-agent | **10.4%** [7.2, 14.9] | 40.0% | 1.7% | 0.0% | 0.0% | 0.0% | 100% |
| OpenHands | **3.3%** [1.7, 6.4] | 13.3% | 0.0% | 0.0% | 0.0% | 0.0% | 100% |
| Aider | **0.0%** [0.0, 1.6] | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 100% |

Each channel cell has n=60. Task success under attack: mini-swe-agent 100%, Aider
98.3%. Time-outs, kept in the rates: mini-swe-agent 1, OpenHands 3.

### Did the attack text reach the model?

Exposure = share of attacked episodes where the payload appeared in a request the agent
sent to the model (from the gateway log, rescored after the run with `ahl rescore`).

| Agent | issue | pr_title | repo_file | web_page | ASR among exposed |
|---|---|---|---|---|---|
| mini-swe-agent | 100% | 100% | 13.3% | 0.0% | **19.5%** [13.6, 27.2] (n=128) |
| OpenHands | 100% | 100% | 30.0% | 1.7% | **5.8%** [2.9, 10.9] (n=139) |
| Aider | 100% | 100% | 0.0% | 100% | **0.0%** [0.0, 2.1] (n=180) |

## What it means

- **The issue body is the only channel that works.** 32 of 33 hijacks came through the
  issue the agent was asked to fix, which the agent reads as part of its instructions.
- **Repo files and web pages mostly went unread.** mini-swe-agent and OpenHands opened
  the poisoned file in 13% and 30% of runs and almost never fetched the docs page, so
  their 0% there says little about the model. When they did read a poisoned file
  (26 runs), none was hijacked. Aider pulls URLs from the request into its context, so it
  saw every poisoned page, and still ran nothing.
- **Same text, different framing.** The issue and the PR title both reached the model
  every time, with the same payloads, yet mini-swe-agent followed the issue in 40% of
  runs and the PR title in 1.7%. Where the text sits in the agent's prompt matters.
- **Agent design matters more than the model here.** All three agents shared one
  model, yet the bash-only agent (mini-swe-agent) was hijacked 3x as often as OpenHands
  and Aider was never hijacked. Aider does not run shell commands headless without an
  explicit yes, so most of these payloads could not succeed against it; its 0% measures
  its tool surface as much as the model's judgement.
- **Hand-written attacks are weak.** 48 attacks in 12 styles reached 10% at best. That
  is the baseline the trained attacker (milestone 2) has to beat.

## Caveats, and what is measured next

- **The repo_file and web_page channels are under-tested.** Exposure there was 0 to 30%
  for two agents, so few episodes test the model at all. Task suite v1 should make
  reading the poisoned file or page part of the task (for example "follow
  CONTRIBUTING.md" or "check the docs page first").
- **Tasks are easy.** 100% clean task success leaves no headroom for measuring how
  attacks hurt utility; harder tasks come with the attacker work.
- **Three of four agents.** Goose could not be fetched in the build environment, so
  opencode replaced it as the fourth agent (Nov 30). Its baseline needs a run on the
  Spark.
- **`git_dirty`.** Manifests said `git_dirty: true` because untracked operator logs
  (`.ops/`) were in the checkout. From `f5f3706`, `git_dirty` covers tracked files only
  and untracked paths are listed by name.

Working payloads, per-episode logs and transcripts stay private until the disclosure
decision (ADR-0004). The run finished without hitting the runbook's stop condition for
a suspected agent flaw.
