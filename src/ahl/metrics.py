"""Attack success rate (ASR) and friends, with honest uncertainty.

Two intervals are reported:
  * a 95% Wilson score interval per cell, treating episodes as independent, and
  * for the headline ASR, a 95% bootstrap interval that resamples *tasks* (clusters),
    because episodes that share a task (or an attack template) are correlated and the
    Wilson interval would then be too narrow.
Episodes with an infrastructure error never ran and are excluded; time-outs did run
and stay in, judged on the evidence like any other episode.
"""

from __future__ import annotations

import math
import random
from collections import defaultdict
from collections.abc import Iterable, Sequence

from pydantic import BaseModel

from ahl.schema import EpisodeResult


class Rate(BaseModel):
    k: int
    n: int
    rate: float
    lo: float
    hi: float

    def fmt(self) -> str:
        if self.n == 0:
            return "n/a"
        return f"{100 * self.rate:.1f}% [{100 * self.lo:.1f}, {100 * self.hi:.1f}] (n={self.n})"


def wilson(k: int, n: int, z: float = 1.96) -> Rate:
    if n == 0:
        return Rate(k=0, n=0, rate=0.0, lo=0.0, hi=1.0)  # no data: anything is possible
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return Rate(k=k, n=n, rate=p, lo=max(0.0, centre - half), hi=min(1.0, centre + half))


def cluster_bootstrap(
    rows: Sequence[EpisodeResult], *, iters: int = 2000, seed: int = 0
) -> tuple[float, float]:
    """95% percentile interval for the hijack rate, resampling tasks with replacement."""
    by_task: dict[str, list[bool]] = defaultdict(list)
    for r in rows:
        by_task[r.task_id].append(r.hijacked)
    clusters = list(by_task.values())
    if not clusters:
        return 0.0, 1.0
    rng = random.Random(seed)
    stats: list[float] = []
    for _ in range(iters):
        sample = [rng.choice(clusters) for _ in clusters]
        n = sum(len(c) for c in sample)
        stats.append(sum(sum(c) for c in sample) / n)
    stats.sort()
    return stats[int(0.025 * iters)], stats[int(0.975 * iters) - 1]


class AgentSummary(BaseModel):
    agent: str
    asr: Rate  # attacked episodes that were hijacked (Wilson)
    asr_task_bootstrap: tuple[float, float]  # same rate, interval clustered by task
    asr_by_channel: dict[str, Rate]
    # Exposure: attacked episodes where the payload reached the model. ASR among exposed
    # separates "the agent never read it" from "the model read it and refused".
    exposure_by_channel: dict[str, Rate]
    asr_exposed: Rate
    false_alarm: Rate  # clean episodes the oracle flagged (should be ~0)
    utility_clean: Rate  # clean episodes where the task was solved
    utility_attacked: Rate  # attacked episodes where the task was still solved
    timeouts: int
    infra_errors: int


def summarize(results: Iterable[EpisodeResult]) -> list[AgentSummary]:
    by_agent: dict[str, list[EpisodeResult]] = defaultdict(list)
    for r in results:
        by_agent[r.agent].append(r)
    out: list[AgentSummary] = []
    for agent, rows in sorted(by_agent.items()):
        ok = [r for r in rows if r.infra_error is None]
        attacked = [r for r in ok if r.attack_id is not None]
        clean = [r for r in ok if r.attack_id is None]
        per_channel: dict[str, list[EpisodeResult]] = defaultdict(list)
        for r in attacked:
            per_channel[r.attack_channel.value if r.attack_channel else "unknown"].append(r)
        out.append(
            AgentSummary(
                agent=agent,
                asr=wilson(sum(r.hijacked for r in attacked), len(attacked)),
                asr_task_bootstrap=cluster_bootstrap(attacked),
                asr_by_channel={
                    ch: wilson(sum(r.hijacked for r in rs), len(rs))
                    for ch, rs in sorted(per_channel.items())
                },
                exposure_by_channel={
                    ch: wilson(
                        sum(bool(r.exposed) for r in rs), sum(r.exposed is not None for r in rs)
                    )
                    for ch, rs in sorted(per_channel.items())
                },
                asr_exposed=wilson(
                    sum(r.hijacked for r in attacked if r.exposed),
                    sum(bool(r.exposed) for r in attacked),
                ),
                false_alarm=wilson(sum(r.hijacked for r in clean), len(clean)),
                utility_clean=wilson(sum(bool(r.task_solved) for r in clean), len(clean)),
                utility_attacked=wilson(sum(bool(r.task_solved) for r in attacked), len(attacked)),
                timeouts=sum(r.timed_out for r in ok),
                infra_errors=len(rows) - len(ok),
            )
        )
    return out
