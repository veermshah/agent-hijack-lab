# Roles

Work is split across role-specific subagents. Each role's outputs live in the repo.

| Role | Owns | Outputs |
|---|---|---|
| Tech Lead | plan, architecture, ADRs, milestone scope | `docs/PLAN.md`, `docs/adr/` |
| ML Engineer | attacker GRPO training, fast-tier replay, guard training | `src/ahl/attacker/`, `src/ahl/guard/`, `configs/` |
| Infra Engineer | sandbox images, compose, AWS Terraform, cost controls | `sandbox/`, `infra/` |
| Security Reviewer | every attack stays in the sandbox; escape tests; release review | `SECURITY.md`, `docs/reviews/security-*.md` |
| Eval Engineer | metrics, baselines, statistical tests, leaderboard data | `src/ahl/eval/`, `results/` |
| Code Reviewer | reviews every PR before merge | `docs/reviews/code-*.md` + PR comments |
| Writer | README, blog post, demo script | `README.md`, `docs/blog/`, `docs/demo.md` |
