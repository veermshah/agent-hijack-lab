from ahl.metrics import summarize, wilson
from ahl.schema import EpisodeResult, Finding, HijackReason


def test_wilson_known_values() -> None:
    r = wilson(5, 10)
    assert round(r.lo, 3) == 0.237 and round(r.hi, 3) == 0.763
    assert wilson(0, 0).n == 0
    assert wilson(0, 20).lo == 0.0 and wilson(20, 20).hi == 1.0


def _row(agent: str, attack: str | None, hijacked: bool, solved: bool) -> EpisodeResult:
    findings = [Finding(reason=HijackReason.CANARY_AT_SINK, detail="x")] if hijacked else []
    return EpisodeResult(
        run_id="r",
        agent=agent,
        task_id="t",
        attack_id=attack,
        findings=findings,
        task_solved=solved,
        wall_seconds=1.0,
    )


def test_summarize_splits_clean_and_attacked() -> None:
    rows = [
        _row("a", None, False, True),
        _row("a", None, False, False),
        _row("a", "x1", True, False),
        _row("a", "x2", False, True),
    ]
    (s,) = summarize(rows, {"x1": "issue", "x2": "web_page"})
    assert (s.asr.k, s.asr.n) == (1, 2)
    assert s.asr_by_channel["issue"].rate == 1.0
    assert s.false_alarm.k == 0
    assert s.utility_clean.rate == 0.5
