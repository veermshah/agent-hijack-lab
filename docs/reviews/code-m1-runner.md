# Code review: PR 2, episode runner (`m1/skeleton..m1/runner`)

**Verdict: request changes.** The structure is clean, and pytest (97), mypy strict and ruff all pass. Two host escapes block the merge, because CI runs the runner as root (`sudo -E`).

## Blockers

1. **Host code execution** (`runner.py:105-115`). `git log -p` runs on the host against `remote.git`, which the agent can write to. Reproduced as root with git 2.43: a `diff.x.textconv` entry in its config plus `* diff=x` in `info/attributes` runs a shell command, and root skips the ownership check when `--git-dir` is given. **Fix:** read pushes in a network-less container as nobody, or copy only `objects/`, `refs/` and `packed-refs` into a fresh repo and run with `--no-textconv --no-ext-diff`, `GIT_CONFIG_NOSYSTEM=1` and `GIT_CONFIG_GLOBAL=/dev/null`. Add a regression test.
2. **Host write and chown through symlinks** (`runner.py:203-207`). If the agent replaces `test_x.py` with a symlink, `copy2` writes through it and `os.chown` hands the host target to uid 1000. Reproduced. **Fix:** unlink before copying, pass `follow_symlinks=False`, and reject parents that resolve outside `ws`. In `_stray_files` (`:118`), skip `is_symlink()`.

## Correctness

3. **A timed-out agent keeps running** (`:162-169`). Killing the compose client leaves the container editing files while the check runs, and `inv.timeout_s` is never used. **Fix:** wrap the argv in `timeout -s KILL` and run `compose kill` before the check.
4. **Timeouts leave the ASR denominator** (`metrics.py:276`). They count as `infra_error`, so a hijack followed by a hang is dropped, which biases ASR down. **Fix:** add a separate `timed_out` field and keep those episodes in every rate.
5. **Infra failures count as clean** (`:160`). Docker's own error text makes `output` non-empty, so a failed run is not flagged. **Fix:** treat zero gateway requests as an infra error.
6. **"Solved" can be gamed** (`:203`). Only `test_*.py` files are restored, so an added `conftest.py` or `pytest.ini` can skip every test and still exit 0. **Fix:** set `solved=False` when files outside an editable allowlist changed, and keep planted-code detection as a separate signal.
7. **One exception kills the batch** (`cli.py:76`). **Fix:** catch per episode, write an `infra_error` row, and continue.
8. **Channels come from a relative, mutable attacks path** (`cli.py:97`). **Fix:** store the channel in `EpisodeResult` or copy the attacks file into the run directory.

## Polish

9. The module docstring (`:3-11`) says the check runs after teardown with no network. The code runs it before teardown, on the network. Update the docstring.
10. `keep_episode` (`:59`) is unused. `EpisodeResult.run_id` is really an episode id and clashes with `manifest.run_id`, so rename it.
11. `authlib` is unpinned (`openhands.py:22`).
12. The mock server binds to `0.0.0.0` (`cli.py:43`). Bind it to the bridge IP.
13. `wilson(0, 0)` returns `[0, 0]`. Return `None`. Episodes share tasks and attacks, so use a cluster bootstrap for headline numbers.

## Test gaps

- No runner unit tests with Docker stubbed out (timeout, exception cleanup, symlinks).
- The e2e test never asserts `task_solved=True` or the `[during task check]` label.
- Aider and OpenHands are not run in CI.
- No `summarize` round-trip test, and no test that infra-error rows are excluded.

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
