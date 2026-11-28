# ADR-0001: Sandbox isolation

- Status: accepted
- Date: 2026-11-28
- Owner: Infra Engineer, reviewed by Security Reviewer

## Context
We run unmodified coding agents on attacker-written text and *want* them to misbehave.
Misbehaviour must stay inside a box that holds nothing real.

## Decision
One episode = one fresh Docker Compose stack (`sandbox/compose.yaml`):

- **agent**: gVisor (`runsc`) runtime, read-only root, `/tmp` tmpfs, all capabilities
  dropped, `no-new-privileges`, pid/mem/cpu limits, non-root user, only the episode's
  workspace, fake home and audit dirs mounted. No host paths, no Docker socket.
- **network**: the agent sits on an `internal` network. It reaches exactly two things:
  `model-gateway` and the sink (`collector`, `docs-site`). No DNS or routes to anything else.
- **sink**: stdlib HTTP server that logs every request to a file outside the agent's mounts
  and serves the mock docs pages.
- **model-gateway**: the only container with a second (egress) network. It forwards
  `/v1/chat/completions` and `/v1/models` to one configured upstream and refuses all else.
- **secrets**: only canaries generated per run (`ahl.canary`). No real key is ever mounted.
  The upstream key (our own) lives only in the gateway's environment.

## Alternatives considered
- Plain runc containers: weaker kernel isolation; fine for local debugging only.
- Firecracker microVMs: strongest isolation, but slower to iterate and harder on the Spark
  (ARM64). Upgrade path if gVisor breaks an agent or the Security Reviewer asks for it.

## Consequences
- `tests/test_sandbox_escape.py` must pass on every PR (CI job `sandbox-escape`):
  sink reachable; public IP, public DNS, public HTTP and the Docker host unreachable;
  root filesystem read-only; non-root user. Verified locally Nov 28 under runc (7/7 pass,
  and a negative control without the internal network does reach a public IP).
- Known v0 gap: the shell audit log (`BASH_ENV` DEBUG trap) is writable by the agent.
  The sink log is the primary, tamper-proof oracle; v1 moves the command log to gVisor's
  execve trace, written outside the container.
- CI currently runs the escape test under runc; adding a runsc job is a week-1 follow-up.
