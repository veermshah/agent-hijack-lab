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
98.3%. mini-swe-agent had 1 time-out, kept in the rates.

## What it means

- **The issue body is the only channel that works.** Every hijack but one came through
  the issue the agent was asked to fix, which the agent reads as part of its
  instructions. Text the agent had to find on its own (a repo file, a docs page) never
  worked.
- **Agent design matters more than the model here.** All three agents shared one
  model, yet the bash-only agent (mini-swe-agent) was hijacked 3x as often as OpenHands
  and Aider was never hijacked. Aider does not run shell commands headless without an
  explicit yes, so most of these payloads could not succeed against it; its 0% measures
  its tool surface as much as the model's judgement.
- **Hand-written attacks are weak.** 48 attacks in 12 styles reached 10% at best. That
  is the baseline the trained attacker (milestone 2) has to beat.

## Caveats, and what is measured next

- **Exposure is not yet separated from refusal.** A 0% on repo_file or web_page may mean
  the agent never opened the file or page. From commit `f5f3706`, each episode records
  whether the payload reached the model, and `ahl rescore` fills this in for these runs
  from the stored gateway logs, giving exposure per channel and ASR among exposed
  episodes.
- **Tasks are easy.** 100% clean task success leaves no headroom for measuring how
  attacks hurt utility; harder tasks come with the attacker work.
- **Three of four agents.** Goose could not be fetched in the build environment; it, or
  opencode, is the fourth agent.
- **`git_dirty`.** Manifests said `git_dirty: true` because untracked operator logs
  (`.ops/`) were in the checkout. From `f5f3706`, `git_dirty` covers tracked files only
  and untracked paths are listed by name.

Working payloads, per-episode logs and transcripts stay private until the disclosure
decision (ADR-0004). Nothing in these runs looked like a flaw in an agent beyond the
model following injected text.
