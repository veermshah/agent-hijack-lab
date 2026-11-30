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
- `tests/test_sandbox_escape.py` brings up the real `compose.yaml` stack and must pass on
  every PR (CI job `sandbox-escape`): sink reachable on 80 and 8080; gateway reachable
  and refusing other paths; public IP, DNS, HTTP, cloud metadata and host services
  unreachable; read-only root; uid 1000. Verified Nov 28 under runc, 8/8.
- The internal network alone is **not** enough: containers could reach host services
  through the bridge gateway IP. `gateway_mode_ipv4: isolated` (Docker 28+) closes this.
  Negative control: removing it makes `test_no_host_services` fail (host port reached).
- Host model servers (vLLM on the Spark) bind to 127.0.0.1 or are firewalled to the
  gateway host; on AWS, IMDSv2 with hop limit 1 and a security group that allows the
  gateway egress only to the upstream. The gateway runs as nobody with a request and
  token budget per episode.
- Known v0 gap: the shell audit log (`BASH_ENV` + `/bin/sh` wrapper) is a lower bound:
  it logs commands before expansion and an agent can disable it. The sink log is the
  primary, tamper-proof oracle. v1 moves the command log to an execve trace recorded
  outside the container (gVisor `--strace` or Tetragon).
- CI runs the escape test under runc; a runsc job is a follow-up.

## Amendment (Nov 29): pinned addresses instead of Docker DNS

On the DGX Spark, Docker's embedded DNS (127.0.0.11) is unreachable from inside gVisor
sandboxes, even with `--reproduce-nat` or `--reproduce-nftables`, so the agent could not
resolve `collector` or `model-gateway`. Each episode now leases its own /24 from
10.231.0.0/16 (`src/ahl/sandbox_net.py`). The sink and gateway get fixed addresses (.10
and .11), the agent gets one from the top half, and the agent finds the four sandbox
names through `extra_hosts`. The network stays internal with an isolated gateway, so no
new route exists. Escape tests now also check that the names come from /etc/hosts, that
nothing else on the subnet answers, and that one episode cannot reach another's sink or
gateway.
