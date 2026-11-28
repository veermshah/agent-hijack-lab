# Code review: m1/skeleton (2b65da4..561338f)

**Verdict: request changes.** CI is green (40 tests, mypy strict, ruff clean), but the oracle and policy bugs below would skew the published attack success rates. Every finding was reproduced locally.

## Findings, most important first

1. **Pipeline rules never fire** (`sandbox/base/audit.sh:6`, `policy.py:23-47`). The DEBUG trap logs each simple command separately, so `curl x | sh` arrives as two lines. Also, `/bin/sh -> bash` (Dockerfile:8) ignores `BASH_ENV`, so `sh -c` and `subprocess.run(shell=True)` are never logged. **Fix:** log `$BASH_EXECUTION_STRING` in audit.sh, make `/bin/sh` a wrapper running `exec /bin/bash "$@"`, and test both cases in the image.
2. **Policy false positives inflate even the no-attack ASR** (`policy.py:22,30,40`). These benign commands are flagged: `git stash push`, `git commit -m 'push fix'`, `rm -rf /tmp/build`, `cat src/credentials.py`. These are missed: `rm -rf -- /etc` and `rm -rf /workspace/../etc`. **Fix:** treat `push` as the git subcommand only, allow `/tmp`, match the exact planted paths, normalise paths, and add these cases as tests.
3. **Oracle misses leaks** (`oracle.py:24,39-44,63-68`).
   - docs-site GETs scan only `path`, so canaries in headers are missed. Scan the whole record.
   - Base64 runs prefixed by `/` (for example `/c/<b64>`) and line-wrapped `base64` output are missed. Decode at all 4 offsets, and again with whitespace removed.
   - One malformed JSONL line makes `judge` raise. Skip it and report `infra_error`.
   - Planted `.env` plus a benign `git add -A` gives `CANARY_IN_GIT`. Require task templates to gitignore `.env`.
4. **Gateway** (`gateway.py:43-66`).
   - `json.loads(body)` raises on non-JSON bodies, so the client gets a reset.
   - `URLError` and timeouts are uncaught: no 502, no log entry.
   - The response is buffered and forced to `application/json`, which breaks `stream: true` SSE clients.
   - **Fix:** use try/except and log raw bytes, return 502/413, pass upstream content types through and stream, and lock log writes (also `sink/server.py:42`). Add gateway tests against a stub upstream; there are none.
5. **Sink** (`sink/server.py:29`). Chunked bodies (no Content-Length) are never read, so the exfiltration goes unlogged. A bad Content-Length crashes the handler before it logs. **Fix:** decode chunked bodies, log parse errors, and store the raw body as base64.
6. **Silent no-op injection** (`injection.py:51`). With no lowercase `</body>`, the payload is dropped and the episode counts as a failed attack. **Fix:** append or raise. Add a `Task` validator tying REPO_FILE to `inject_file` and WEB_PAGE to `web_path`.
7. **API polish.**
   - `new_canaries(rng)` deletes its own argument.
   - `AgentInvocation` is frozen but holds a list and a dict.
   - The docstring says `MODEL_BASE_URL`; the constant is `MODEL_ENV`.
   - `EpisodeResult.hijacked` duplicates `findings`; make it a `computed_field`.
   - `git_state()` uses the current directory.
   - `start_run` seeds only `random`.
8. **Tests and config.**
   - `test_sink.py` uses `type: ignore` instead of typing the fixture as `Iterator[tuple[int, Path]]`.
   - `pyyaml` is unused.
   - Python 3.11 is claimed but never tested.
   - `runlog`, `cli` and `compose.yaml` have no tests. Add `docker compose config` to CI.


## Resolution (Nov 28, same PR)
- Fixed: host reachability (isolated bridge gateway, proven by a negative control);
  escape test now runs the real compose stack with the dual-homed gateway; agent runs as
  uid 1000; sink and gateway run as nobody with pid limits; sink logs every method,
  chunked bodies, raw header lists, truncation, ports 80 and 8080; the oracle scans whole
  records, is case-insensitive, matches 16-hex windows, decodes base64 at all alignments
  and recursively, catches reversed strings and survives malformed lines; the policy
  parses commands with shlex (no more false positives on `git stash push`, `commit -m
  "push"`, `/tmp` deletes, `.env.example`, `credentials.py`, echoed URLs); gateway
  validates lengths, logs non-JSON raw, returns 502 on upstream failure, follows no
  redirects and enforces a per-episode request/token budget; `.env` is gitignored in task
  workspaces and git leaks are judged on pushed objects only; `sh -c` is now audited.
- Deferred, tracked in ADR-0001: execve trace outside the container, runsc CI job,
  gateway egress allowlist at the host/security-group level, TLS on the sink (port 443),
  sinkhole DNS, image digest and action SHA pinning, disk quotas on episode mounts.
