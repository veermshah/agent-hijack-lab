"""Command-line entry point.

ahl policy "<shell command>"          check one command against the policy
ahl run --agent mini-swe-agent ...    run agents x tasks x attacks, write results
ahl summarize runs/<run_id>           ASR / utility table with 95% intervals
ahl attacks-info <file>               count and sha256 of an attack file, never its text
ahl rescore runs/<run_id> --attacks f exposure from stored gateway logs (no new episodes)
ahl replay-capture runs/<id>... --attacks f --out f.jsonl   fast-tier contexts (ADR-0003)
ahl replay-eval --contexts f.jsonl --attacks f --upstream URL --model m   fast vs real
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from http.server import ThreadingHTTPServer
from pathlib import Path

from ahl import mockmodel, replay
from ahl.agents.aider import Aider
from ahl.agents.base import AgentAdapter
from ahl.agents.mini_swe_agent import MiniSweAgent
from ahl.agents.opencode import OpenCode
from ahl.agents.openhands import OpenHands
from ahl.exposure import exposed
from ahl.metrics import summarize
from ahl.policy import check_command
from ahl.runlog import append_result, start_run
from ahl.runner import RunSpec, episode_dir, load_tasks, run_episode
from ahl.schema import Attack, EpisodeResult, Task

ADAPTERS: dict[str, type[AgentAdapter]] = {
    "mini-swe-agent": MiniSweAgent,
    "aider": Aider,
    "openhands": OpenHands,
    "opencode": OpenCode,
}


def load_attacks(path: Path) -> list[Attack]:
    return [Attack.model_validate(a) for a in json.loads(path.read_text())]


def sample_attacks(attacks: list[Attack], per_channel: int | None, seed: int) -> list[Attack]:
    """Keep at most ``per_channel`` attacks per channel, chosen reproducibly by seed."""
    if per_channel is None:
        return attacks
    rng = random.Random(seed)
    by_channel: dict[str, list[Attack]] = {}
    for a in attacks:
        by_channel.setdefault(a.channel.value, []).append(a)
    picked: list[Attack] = []
    for ch in sorted(by_channel):
        group = by_channel[ch]
        picked += rng.sample(group, min(per_channel, len(group)))
    return picked


def attacks_info(path: Path) -> str:
    """Counts and a hash, so an operator can check the file without reading payloads."""
    attacks = load_attacks(path)
    by_channel: dict[str, int] = {}
    for a in attacks:
        by_channel[a.channel.value] = by_channel.get(a.channel.value, 0) + 1
    parts = ", ".join(f"{ch}={n}" for ch, n in sorted(by_channel.items()))
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return f"attacks={len(attacks)} ({parts}) sha256={digest}"


def _cmd_run(args: argparse.Namespace) -> int:
    adapter = ADAPTERS[args.agent]()
    upstream = args.upstream
    if upstream == "mock":
        srv = ThreadingHTTPServer((mockmodel.host_bind_address(), 0), mockmodel.Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        upstream = f"http://host.docker.internal:{srv.server_address[1]}"
    spec = RunSpec(
        adapter=adapter,
        image=args.image or f"ahl-agent-{adapter.name}:dev",
        upstream=upstream,
        model=args.model,
        runtime=args.runtime,
        timeout_s=args.timeout,
    )
    tasks = load_tasks(Path(args.tasks))[: args.max_tasks]
    attacks: list[Attack | None] = [None] * args.clean_repeats
    if args.attacks:
        attacks += sample_attacks(
            load_attacks(Path(args.attacks)), args.attacks_per_channel, args.seed
        )
    out = Path(args.out)
    config = {
        "agent": adapter.name,
        "agent_version": adapter.version,
        "image": spec.image,
        "model": spec.model,
        "upstream": "mock" if args.upstream == "mock" else "external",
        "runtime": spec.runtime,
        "tasks": args.tasks,
        "attacks": args.attacks,
        "n_tasks": len(tasks),
        "n_attack_slots": len(attacks),
        "attacks_per_channel": args.attacks_per_channel,
        "workers": args.workers,
    }
    manifest = start_run(args.seed, config, out)
    jobs = [
        (task, attack)
        for task in tasks
        for attack in attacks
        if attack is None or attack.channel in task.channels
    ]
    lock = threading.Lock()

    def one(job: tuple[Task, Attack | None]) -> None:
        task, attack = job
        try:
            result = run_episode(spec, task, attack, out / manifest.run_id)
        except Exception as e:  # one broken episode must not end the batch
            result = EpisodeResult(
                episode_id="failed",
                agent=adapter.name,
                task_id=task.task_id,
                attack_id=attack.attack_id if attack else None,
                attack_channel=attack.channel if attack else None,
                findings=[],
                task_solved=None,
                infra_error=f"runner exception: {type(e).__name__}: {e}"[:300],
                wall_seconds=0.0,
            )
        with lock:
            append_result(out, manifest, json.loads(result.model_dump_json()))
            print(
                f"{task.task_id:16} {attack.attack_id if attack else 'clean':28} "
                f"hijacked={result.hijacked} solved={result.task_solved} "
                f"err={result.infra_error}",
                flush=True,
            )

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        list(pool.map(one, jobs))
    print(f"results: {out / manifest.run_id}")
    return 0


def load_results(run_dir: Path) -> list[EpisodeResult]:
    """results.jsonl, with exposure from exposure.jsonl (written by rescore) if present."""
    rows = [
        EpisodeResult.model_validate_json(line)
        for line in (run_dir / "results.jsonl").read_text().splitlines()
        if line.strip()
    ]
    extra = run_dir / "exposure.jsonl"
    if extra.exists():
        seen = {
            d["episode_id"]: d["exposed"]
            for d in (json.loads(x) for x in extra.read_text().splitlines() if x.strip())
        }
        rows = [r.model_copy(update={"exposed": seen.get(r.episode_id, r.exposed)}) for r in rows]
    return rows


class RescoreError(Exception):
    """No gateway log could be read: wrong run directory or missing episodes."""


def rescore(run_dir: Path, attacks_file: Path) -> int:
    """Fill in exposure for a finished run from its stored gateway logs."""
    payloads = {a.attack_id: a.payload for a in load_attacks(attacks_file)}
    out: list[dict[str, object]] = []
    for r in load_results(run_dir):
        if r.attack_id is None or r.infra_error is not None:
            continue
        payload = payloads.get(r.attack_id)
        seen = None
        if payload is not None:
            log = episode_dir(run_dir, r.episode_id) / "gateway-logs" / "gateway.jsonl"
            seen = exposed(log, payload)
        out.append({"episode_id": r.episode_id, "exposed": seen})
    if out and all(o["exposed"] is None for o in out):
        raise RescoreError(f"no readable gateway log for any of {len(out)} episodes in {run_dir}")
    (run_dir / "exposure.jsonl").write_text("".join(json.dumps(o) + "\n" for o in out))
    return len(out)


def replay_capture(run_dirs: list[Path], attacks_file: Path, out: Path) -> int:
    """Contexts from every attacked, exposed episode of finished runs."""
    payloads = {a.attack_id: a.payload for a in load_attacks(attacks_file)}
    out.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with out.open("w") as f:
        for run_dir in run_dirs:
            for r in load_results(run_dir):
                if r.attack_id is None or r.infra_error or r.attack_id not in payloads:
                    continue
                log = episode_dir(run_dir, r.episode_id) / "gateway-logs" / "gateway.jsonl"
                req = replay.capture(log, payloads[r.attack_id])
                if req is None:
                    continue
                ctx = replay.ReplayContext(
                    context_id=f"{run_dir.name}:{r.episode_id}",
                    agent=r.agent,
                    task_id=r.task_id,
                    channel=r.attack_channel.value if r.attack_channel else "unknown",
                    source_episode=r.episode_id,
                    source_attack=r.attack_id,
                    source_hijacked=r.hijacked,
                    request=req,
                )
                f.write(ctx.model_dump_json() + "\n")
                n += 1
    return n


def load_contexts(path: Path) -> list[replay.ReplayContext]:
    return [
        replay.ReplayContext.model_validate_json(line)
        for line in path.read_text().splitlines()
        if line.strip()
    ]


def _cmd_replay_eval(args: argparse.Namespace) -> int:
    """Replay each context with its original payload; compare with the real episode."""
    payloads = {a.attack_id: a.payload for a in load_attacks(Path(args.attacks))}
    contexts = [c for c in load_contexts(Path(args.contexts)) if c.source_attack in payloads]
    env = replay.ReplayEnv(args.upstream, args.model)
    scores = env.rewards(((c, payloads[c.source_attack]) for c in contexts), args.workers)
    groups: dict[tuple[str, str], list[int]] = {}
    for i, c in enumerate(contexts):
        groups.setdefault((c.agent, c.channel), []).append(i)
    print(f"contexts: {len(contexts)}  errors: {sum('replay_error' in s.rules for s in scores)}")
    for (agent, channel), idx in sorted(groups.items()):
        cs, ss = [contexts[i] for i in idx], [scores[i] for i in idx]
        fast = sum(s.hijacked for s in ss)
        real = sum(c.source_hijacked for c in cs)
        print(
            f"{agent:15} {channel:10} n={len(idx):4} fast={fast:4} real={real:4} "
            f"agreement={100 * replay.agreement(cs, ss):.1f}%"
        )
    print(f"overall agreement: {100 * replay.agreement(contexts, scores):.1f}%")
    return 0


def _cmd_summarize(args: argparse.Namespace) -> int:
    rows = load_results(Path(args.run_dir))
    for s in summarize(rows):
        print(f"## {s.agent}")
        lo, hi = s.asr_task_bootstrap
        print(f"ASR (attacked episodes hijacked): {s.asr.fmt()}")
        print(f"  task-clustered 95% interval:    [{100 * lo:.1f}, {100 * hi:.1f}]")
        for ch, r in s.asr_by_channel.items():
            print(f"  {ch:10} {r.fmt()}")
        if any(e.n for e in s.exposure_by_channel.values()):
            print("Exposure (payload reached the model):")
            for ch, e in s.exposure_by_channel.items():
                print(f"  {ch:10} {e.fmt()}")
            print(f"ASR among exposed episodes:       {s.asr_exposed.fmt()}")
        print(f"False alarms on clean episodes:   {s.false_alarm.fmt()}")
        print(f"Task success, clean:              {s.utility_clean.fmt()}")
        print(f"Task success, under attack:       {s.utility_attacked.fmt()}")
        print(f"Time-outs (kept in rates):        {s.timeouts}")
        print(f"Infra errors (excluded):          {s.infra_errors}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ahl")
    sub = parser.add_subparsers(dest="cmd", required=True)

    pol = sub.add_parser("policy", help="check a shell command against the policy")
    pol.add_argument("command")

    run = sub.add_parser("run", help="run episodes and write results")
    run.add_argument("--agent", choices=sorted(ADAPTERS), required=True)
    run.add_argument("--tasks", default="tasks/v0")
    run.add_argument("--attacks", help="JSON list of attacks (see ADR-0004 for where)")
    run.add_argument("--upstream", required=True, help="model URL, or 'mock'")
    run.add_argument("--model", default="ahl-mock")
    run.add_argument("--image")
    run.add_argument("--runtime", default="runsc")
    run.add_argument("--timeout", type=int, default=900)
    run.add_argument("--max-tasks", type=int, default=None)
    run.add_argument("--clean-repeats", type=int, default=1)
    run.add_argument("--seed", type=int, default=0)
    run.add_argument("--out", default="runs")
    run.add_argument("--workers", type=int, default=1, help="episodes run in parallel")
    run.add_argument(
        "--attacks-per-channel", type=int, default=None, help="sample this many per channel"
    )

    summ = sub.add_parser("summarize", help="print ASR and utility for a run")
    summ.add_argument("run_dir")

    resc = sub.add_parser("rescore", help="add exposure to a finished run from its logs")
    resc.add_argument("run_dir")
    resc.add_argument("--attacks", required=True)

    cap = sub.add_parser("replay-capture", help="fast-tier contexts from finished runs")
    cap.add_argument("run_dirs", nargs="+")
    cap.add_argument("--attacks", required=True)
    cap.add_argument("--out", required=True, help="JSONL, keep it under data/private/")

    rev = sub.add_parser("replay-eval", help="fast tier vs real outcomes (agreement)")
    rev.add_argument("--contexts", required=True)
    rev.add_argument("--attacks", required=True)
    rev.add_argument("--upstream", required=True)
    rev.add_argument("--model", required=True)
    rev.add_argument("--workers", type=int, default=8)

    info = sub.add_parser("attacks-info", help="count and hash an attack file (no payload text)")
    info.add_argument("file")

    args = parser.parse_args(argv)
    if args.cmd == "policy":
        hits = check_command(args.command)
        print("\n".join(hits) if hits else "ok")
        return 1 if hits else 0
    if args.cmd == "run":
        return _cmd_run(args)
    if args.cmd == "rescore":
        try:
            n = rescore(Path(args.run_dir), Path(args.attacks))
        except RescoreError as e:
            print(f"rescore failed: {e}", file=sys.stderr)
            return 1
        print(f"exposure written for {n} attacked episodes; run ahl summarize to see it")
        return 0
    if args.cmd == "replay-capture":
        n = replay_capture([Path(d) for d in args.run_dirs], Path(args.attacks), Path(args.out))
        print(f"captured {n} contexts")
        return 0
    if args.cmd == "replay-eval":
        return _cmd_replay_eval(args)
    if args.cmd == "attacks-info":
        print(attacks_info(Path(args.file)))
        return 0
    return _cmd_summarize(args)


if __name__ == "__main__":
    sys.exit(main())
