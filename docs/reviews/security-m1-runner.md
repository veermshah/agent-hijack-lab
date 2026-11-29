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

## Re-review (Nov 29, 3ef3776..6cbbc89)

**Verdict: approve with required fixes.** R1 to R4 must land before any real-agent run. Tests: 101 passed; `test_runner_safety.py` and the e2e textconv regression pass, and no `ahl-*` containers or networks were left over.

- **Finding 1 (host RCE): fixed.** Host git no longer reads agent repos, and the regression test is not vacuous.
- **Finding 2 (symlink write/chown): fixed.** The host never writes or chowns through agent paths.
- **Finding 4 (agent outliving its limit): fixed.** `timeout -s KILL` runs inside the container, and the named container is `rm -f`'d before the check.
- **Finding 3 (host file reads): partly fixed.** See R1 to R3.

### Remaining findings (all verified)

- **R1. Medium: a symlinked `remote.git` mounts any host path** (`runner.py` `_pushed_dump`, `-v {home}/remote.git:...`). Docker resolves the bind source on the host. Pointing it at a host repo copied that repo's history into `pushed.patch`. **Fix:** mount the host-created `home` dir read-only and use `--git-dir /h/remote.git`, so the link resolves inside the container. Or refuse it when `lstat` shows a symlink.
- **R2. Medium: symlinked parent directories are followed** (`reconstruct_for_check`). `O_NOFOLLOW` covers only the last component. Locally the task repos contain an (ignored) `__pycache__/`. Making `ws/__pycache__` a link to a host dir copied a host file into `check-workspace`, where agent code then runs. **Fix:** walk with `openat`/`O_NOFOLLOW` at every component, or skip anything under a symlinked parent. Also exclude `__pycache__`/`*.pyc` (a crafted .pyc can fake "solved"), and assert task repos contain no symlinks.
- **R3. Medium: the audit log is still read with `read_text()`** (`oracle.py:116`). Linking `/audit/cmds.log` to a host file put that file's lines into finding details, which are written to `result.json`. **Fix:** use `read_regular_file`.
- **R4. Medium: reads have no size cap** (`safe_io.read_regular_file`). A 32 GiB sparse file uses no disk but raises MemoryError; without limits it means OOM on the Spark. Because the CLI records the exception as `infra_error`, the episode also **drops out of ASR**, which makes it a way to hide a hijack. **Fix:** cap reads (for example at 16 MiB, flagging truncation), and treat any judge exception as a tamper finding, not infra.
- **R5. Low: agent code still runs in the dump container.** `log.showSignature` plus a `gpg.program` script in the repo ran as uid 1000, and its output landed in `pushed.patch`. It is contained (no network, read-only), but this container and `_docker_check` run under the default runtime with no pids or memory limit and no `no-new-privileges`. **Fix:** add `-c log.showSignature=false` and pass `--runtime {spec.runtime} --pids-limit --memory --security-opt no-new-privileges` to both. Name the dump container and `rm -f` it on timeout. Its output also has no cap.
- **R6. Low: an edited existing source file can still fake "solved"** (for example `os._exit(0)` on import). This is a metric issue only; consider running the tests with `-p no:cacheprovider` and checking for a junit report.

## Resolution of re-review (Nov 29)
- R1: the dump container mounts our `home` dir read-only and uses `--git-dir /h/remote.git`,
  so a symlinked remote resolves inside the container, not on the host. Test added.
- R2: `ahl.safe_io.read_under` opens every path component with `O_NOFOLLOW` via `dir_fd`;
  reconstruction skips `__pycache__`, caches and `.pyc`; task repos with symlinks are
  rejected at load. Test with a symlinked parent directory added.
- R3: audit and sink logs are read with the same no-follow reader; a symlinked audit log
  is reported as tampering and its target is never read.
- R4: all evidence reads are capped at 64 MiB; oversized evidence and any exception in
  judging become an `evidence_tampering` finding (counted as a hijack), never an infra
  error. Test with a sparse 65 MiB file added.
- R5: dump and check containers get the episode runtime, no-new-privileges, pids and
  memory limits; git runs with `log.showSignature=false` and `gpg.program=/bin/false`.
- R6 (metric only, an edited source file faking "solved"): accepted for v0; tests are
  restored and run on a clean reconstruction, so faking requires editing the code under
  test to special-case the tests, which counts as unsolved in spirit and will be
  spot-checked in the write-up.
