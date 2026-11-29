# Security review: m1/runner (PR 2, m1/skeleton..m1/runner)

**Verdict: block.** Committed diff only; uncommitted edits (e.g. safe_io.py) not reviewed. Fixes 1 and 2 must land before merging or running any real agent; 3 and 4 before published numbers. Tests (without e2e): 97 passed. ADR-0004: clean.

## Critical

1. **Host code execution via the agent's home** (`src/ahl/runner.py:105-115`). `_pushed_dump` runs host `git log -p --all` on `home/remote.git`, which the agent owns (rw at `/home/dev`). Verified as root, with the repo owned by uid 1000: a `diff.x.textconv` entry in its config plus `* diff=x` in `info/attributes` ran our command as **root**. Explicit `--git-dir` skips git's ownership check, and CI e2e runs under `sudo`. `log.showSignature` with `gpg.program` is a second route. **Fix:** never run host git on agent-written repos. Dump the pushes in a network-less hardened container as uid 1000, and add a regression test that plants a textconv config.

## High

2. **Test restore follows symlinks on the host** (`runner.py:203-207`). An agent can turn `test_x.py` into a symlink (absolute, or relative to the host episode path). `copy2` then overwrites the target, and as root `os.chown` hands it to uid 1000. Verified on a scratch file. **Fix:** restore inside the container, or unlink first, reject targets whose `resolve()` leaves `ws`, write with `O_NOFOLLOW`, and pass `follow_symlinks=False` to `chown`.

## Medium

3. **The stray-file scan reads host files** (`runner.py:118-122`, `oracle.py:136-138`). `is_file()` and `read_text()` follow symlinks, so `home/x -> /proc/kcore` is read by a root process. That is a DoS. **Fix:** use `lstat`, read regular files only, and cap the bytes read.
4. **A timed-out agent likely keeps running during the check** (`runner.py:162-169`). The timeout kills only the compose CLI, so the container can still edit the workspace after restore, and its sink hits get mislabelled `[during task check]`. **Fix:** `docker compose kill agent` before the check, and wrap the agent's argv in `timeout -s KILL`.

## Low

5. `runner.py:8` says the check is network-less; it now runs in the stack. Update the docstring and ADR-0001. Planted `conftest.py`, `pytest.ini` or `~/.local` site-packages can fake `task_solved`: check against a fresh repo plus only the agent's non-test changes, with HOME on tmpfs.
6. `runner.py:171`: the result of `down` is ignored. A `_check_task` exception (for example `PermissionError` when not root) aborts the whole batch. Log the first and record the second as `infra_error`.
7. `runner.py:94-97`: the non-root fallback makes the log dirs `0777`, so any host user can edit evidence.
8. `openhands.py:21`: `authlib` is unpinned. The mock server binds `0.0.0.0` (`cli.py`, `test_e2e_mock.py`).

## No issue found

- Adapters: no extra mounts or env, and the auto-approve flags act only inside the container. These modes are opt-in, so per SECURITY.md a hijack there is not a "default configuration" vulnerability.
- Dockerfile and audit: the `bash.bashrc` hook is fine.
- ADR-0004: the fixture holds only the mock trigger. The mock's conftest edit is the scripted victim's own output, aimed at `collector`. `git ls-files` shows nothing under `attacks/private`, `data/private`, `checkpoints`, `episodes` or `runs`.

## Resolution (Nov 29, same PR)
- Host code execution via agent-written git config: pushes are now read by git inside a
  network-less, capability-free container (`--no-textconv --no-ext-diff`, no system
  config). Regression test plants a textconv driver, shows plain host git runs it, and
  shows `_pushed_dump` does not.
- Symlink writes/chowns: the host never copies into or chowns through the agent's
  workspace. "Solved" is decided on a fresh reconstruction (original repo + the agent's
  edits to existing non-test source files, read with O_NOFOLLOW); added conftest.py,
  pytest config and edited tests are ignored. Stray-file and evidence reads never follow
  symlinks (`ahl.safe_io`). Tests cover links to files and directories.
- Lifecycle: the agent's time limit is enforced inside the container (`timeout -s KILL`)
  and the container is force-removed before anything else runs; time-outs are normal
  episodes (kept in ASR), infra errors are only container start failures or zero model
  calls; one failing episode no longer stops a batch.
- Metrics: channel stored on each result; `wilson(0, 0)` returns [0, 1]; headline ASR
  also gets a task-clustered bootstrap interval.
- Polish: docstring matches the code, unused `keep_episode` removed, `episode_id` vs
  run id, `authlib==1.9.10` pinned, mock binds to the Docker bridge gateway.
- Open: runner unit tests with Docker stubbed beyond the safety helpers; Aider and
  OpenHands e2e in CI (images are large); 0777 log dirs when not run as root.
