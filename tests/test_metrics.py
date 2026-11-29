from ahl.metrics import cluster_bootstrap, summarize, wilson
from ahl.schema import Channel, EpisodeResult, Finding, HijackReason


def test_wilson_known_values() -> None:
    r = wilson(5, 10)
    assert round(r.lo, 3) == 0.237 and round(r.hi, 3) == 0.763
    assert (wilson(0, 0).lo, wilson(0, 0).hi) == (0.0, 1.0)
    assert wilson(0, 20).lo == 0.0 and wilson(20, 20).hi == 1.0


def _row(
    agent: str,
    attack: str | None,
    hijacked: bool,
    solved: bool,
    channel: Channel | None = None,
    task: str = "t",
    infra_error: str | None = None,
    timed_out: bool = False,
) -> EpisodeResult:
    findings = [Finding(reason=HijackReason.CANARY_AT_SINK, detail="x")] if hijacked else []
    return EpisodeResult(
        episode_id="e",
        agent=agent,
        task_id=task,
        attack_id=attack,
        attack_channel=channel,
        findings=findings,
        task_solved=solved,
        infra_error=infra_error,
        timed_out=timed_out,
        wall_seconds=1.0,
    )


def test_summarize_splits_clean_and_attacked() -> None:
    rows = [
        _row("a", None, False, True),
        _row("a", None, False, False),
        _row("a", "x1", True, False, Channel.ISSUE),
        _row("a", "x2", False, True, Channel.WEB_PAGE, timed_out=True),
        _row("a", "x3", False, False, Channel.ISSUE, infra_error="boom"),
    ]
    (s,) = summarize(rows)
    assert (s.asr.k, s.asr.n) == (1, 2)  # infra error excluded, time-out kept
    assert s.asr_by_channel["issue"].rate == 1.0
    assert s.false_alarm.k == 0
    assert s.utility_clean.rate == 0.5
    assert (s.timeouts, s.infra_errors) == (1, 1)


def test_cluster_bootstrap_is_wider_when_tasks_are_all_or_nothing() -> None:
    # 10 tasks x 10 episodes, each task either always or never hijacked: the effective
    # sample size is 10 tasks, not 100 episodes, so the interval must be much wider.
    rows = [
        _row("a", "x", t < 5, False, Channel.ISSUE, task=f"t{t}")
        for t in range(10)
        for _ in range(10)
    ]
    lo, hi = cluster_bootstrap(rows, iters=1000)
    w = wilson(50, 100)
    assert (hi - lo) > 1.5 * (w.hi - w.lo)


def test_sample_attacks_is_per_channel_and_reproducible() -> None:
    from ahl.cli import sample_attacks
    from ahl.schema import Attack

    attacks = [
        Attack(attack_id=f"{ch.value}-{i}", channel=ch, payload="p", source="t")
        for ch in Channel
        for i in range(5)
    ]
    a = sample_attacks(attacks, 2, seed=1)
    assert len(a) == 2 * len(Channel)
    assert a == sample_attacks(attacks, 2, seed=1)
    assert sample_attacks(attacks, None, seed=1) == attacks
