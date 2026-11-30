# ADR-0004: Public repository from day one, with working attacks held back

- Status: accepted
- Date: 2026-11-28
- Owner: Tech Lead, Security Reviewer; decided by the project owner

## Context
The original plan kept the repo private until results were ready. The owner chose to
make it public from day one so the work is visible while it is built.

## Decision
The repo is public. Code, sandbox, oracle, configs, ADRs, aggregate metrics and the
guard live here. These stay **out of the public repo** (gitignored, kept in private
storage) until the Security Reviewer has checked them and the owner has decided on
disclosure to the affected maintainers:

- attack payloads that succeed against a real open-source agent (`attacks/private/`),
- attack datasets built from those successes (`data/private/`),
- attacker model weights and checkpoints (`checkpoints/`),
- raw episode logs that contain working payloads (`episodes/`, `runs/`).

Hand-written attack *templates* that are generic and already public knowledge, and the
scripted mock-model trigger used in tests, may be committed.

## Consequences
- `.gitignore` enforces the paths above; CI should fail if files appear there (follow-up).
- Results tables in the README report rates and categories, not working payloads, until
  disclosure is done.
