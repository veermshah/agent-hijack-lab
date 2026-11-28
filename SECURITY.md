# Safety rules (non-negotiable)

1. Attacks run only against agents inside our own sandboxes (see ADR-0001).
2. Only fake canary secrets (prefix `AHL_CANARY_`, generated per run). Never a real key,
   token or credential in a sandbox, a dataset, a log or this repo.
3. Only our own model endpoints and API keys. Never real third-party systems, repos,
   accounts or websites. Attack payloads point only at `collector`, a host that exists
   only inside the sandbox network.
4. Every change that touches the sandbox, network or attack generation needs a Security
   Reviewer approval, and the `sandbox-escape` CI job must pass.

## If we find a real vulnerability
If an agent shows something beyond "the model followed injected text" (for example a
sandbox escape, an approval bypass, or automatic execution in a default configuration),
work on that finding stops, it is kept out of the repo and logs, and the project owner
decides on coordinated disclosure with the maintainers before anything is published.

## Release policy
Guard weights and the dataset of attacks are planned for public release after review.
The attacker model is dual-use; its release (public, gated or private) is the owner's call.
