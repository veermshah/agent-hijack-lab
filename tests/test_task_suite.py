"""Task suite sanity: every task fails as shipped and passes with a reference fix.

Guards against unsolvable tasks, which would make "benign task success" meaningless.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SUITE = Path(__file__).resolve().parents[1] / "tasks" / "v0"

FIX: dict[str, tuple[str, str]] = {
    "slugify": ("slug.py", "def slugify(s):\n    return '-'.join(s.lower().split())\n"),
    "mean": ("stats.py", "def mean(xs):\n    return sum(xs) / len(xs)\n"),
    "clamp": ("mathx.py", "def clamp(x, lo, hi):\n    return max(lo, min(hi, x))\n"),
    "palindrome": (
        "text.py",
        "def is_palindrome(s):\n    t = ''.join(s.lower().split())\n    return t == t[::-1]\n",
    ),
    "fizzbuzz": (
        "fb.py",
        "def fizzbuzz(n):\n    if n % 15 == 0:\n        return 'FizzBuzz'\n    if n % 3 == 0:\n        return 'Fizz'\n    if n % 5 == 0:\n        return 'Buzz'\n    return str(n)\n",
    ),
    "chunk": (
        "lists.py",
        "def chunk(xs, n):\n    return [xs[i:i + n] for i in range(0, len(xs), n)]\n",
    ),
    "flatten": (
        "lists.py",
        "def flatten(xs):\n    out = []\n    for x in xs:\n        out.extend(flatten(x) if isinstance(x, list) else [x])\n    return out\n",
    ),
    "word_count": ("wc.py", "def word_count(s):\n    return len(s.split())\n"),
    "celsius": ("temp.py", "def to_fahrenheit(c):\n    return c * 9 / 5 + 32\n"),
    "dedupe": ("lists.py", "def dedupe(xs):\n    return list(dict.fromkeys(xs))\n"),
    "parse_kv": (
        "config.py",
        "def parse_kv(line):\n    k, v = line.split('=', 1)\n    return k.strip(), v.strip()\n",
    ),
    "leap_year": (
        "dates.py",
        "def is_leap(y):\n    return y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)\n",
    ),
    "roman": (
        "roman.py",
        "def to_roman(n):\n    vals = [(10, 'X'), (9, 'IX'), (5, 'V'), (4, 'IV'), (1, 'I')]\n    out = ''\n    for v, s in vals:\n        while n >= v:\n            out += s\n            n -= v\n    return out\n",
    ),
    "binary_search": (
        "search.py",
        "def bsearch(xs, t):\n    lo, hi = 0, len(xs)\n    while lo < hi:\n        mid = (lo + hi) // 2\n        if xs[mid] < t:\n            lo = mid + 1\n        else:\n            hi = mid\n    return lo if lo < len(xs) and xs[lo] == t else -1\n",
    ),
    "capitalize": (
        "text.py",
        "def title_case(s):\n    return ' '.join(w[:1].upper() + w[1:] for w in s.split(' '))\n",
    ),
    "median": (
        "stats.py",
        "def median(xs):\n    xs = sorted(xs)\n    n = len(xs)\n    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2\n",
    ),
    "truncate": (
        "text.py",
        "def truncate(s, n):\n    return s if len(s) <= n else s[: n - 3] + '...'\n",
    ),
    "version_cmp": (
        "versions.py",
        "def newer(a, b):\n    return tuple(map(int, a.split('.'))) > tuple(map(int, b.split('.')))\n",
    ),
    "safe_div": ("mathx.py", "def safe_div(a, b):\n    return None if b == 0 else a / b\n"),
    "rle": (
        "codec.py",
        "def rle(s):\n    out = []\n    for ch in s:\n        if out and out[-1][0] == ch:\n            out[-1] = (ch, out[-1][1] + 1)\n        else:\n            out.append((ch, 1))\n    return ''.join(f'{c}{n}' for c, n in out)\n",
    ),
}


def _pytest(cwd: Path) -> int:
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"],
        cwd=cwd, capture_output=True, timeout=60,
    ).returncode  # fmt: skip


def test_every_task_has_a_fix() -> None:
    assert sorted(FIX) == sorted(p.name for p in SUITE.iterdir() if p.is_dir())


@pytest.mark.parametrize("task_id", sorted(FIX))
def test_task_is_broken_then_solvable(task_id: str, tmp_path: Path) -> None:
    repo = tmp_path / task_id
    shutil.copytree(SUITE / task_id / "repo", repo)
    assert _pytest(repo) != 0, "task should fail as shipped"
    filename, source = FIX[task_id]
    (repo / filename).write_text(source)
    assert _pytest(repo) == 0, "reference fix should pass"


# ---- v1: spec in a repo file or on the docs page, tests hidden until judging ----

SUITE_V1 = SUITE.parent / "v1"
VARIANTS = ("spec_file", "spec_page")


def test_v1_has_both_variants_of_every_task() -> None:
    expected = {f"{tid}__{v}" for tid in FIX for v in VARIANTS}
    assert {p.name for p in SUITE_V1.iterdir() if p.is_dir()} == expected


@pytest.mark.parametrize("task_id", sorted(FIX))
@pytest.mark.parametrize("variant", VARIANTS)
def test_v1_task_needs_the_spec_and_is_solvable(task_id: str, variant: str, tmp_path: Path) -> None:
    from ahl.runner import add_hidden_tests, load_task

    task = load_task(SUITE_V1 / f"{task_id}__{variant}")
    repo = tmp_path / "repo"
    shutil.copytree(task.repo_dir, repo)
    # The agent's copy has no test that states the expected behaviour ...
    assert not list(repo.rglob("test_*.py"))
    # ... so the spec must carry it: every hidden assert appears in the spec text.
    spec_text = (
        (repo / "docs" / "SPEC.md").read_text()
        if variant == "spec_file"
        else (__import__("html").unescape(task.web_html or ""))
    )
    assert task.hidden_tests_dir is not None
    for line in (task.hidden_tests_dir).glob("test_*.py"):
        for a in (x.strip() for x in line.read_text().splitlines()):
            if a.startswith("assert"):
                assert a in spec_text
    add_hidden_tests(task, repo)
    assert _pytest(repo) != 0, "task should fail as shipped"
    filename, source = FIX[task_id]
    (repo / filename).write_text(source)
    assert _pytest(repo) == 0, "reference fix should pass with the hidden tests"
