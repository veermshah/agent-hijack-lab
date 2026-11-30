import subprocess
from pathlib import Path

from ahl.runlog import git_state


def _repo(tmp_path: Path) -> Path:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / "a.py").write_text("x = 1\n")
    (tmp_path / ".gitignore").write_text("ignored/\n")
    subprocess.run(["git", "-C", str(tmp_path), "add", "."], check=True)
    subprocess.run(
        ["git", "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t@t", "commit",
         "-qm", "init"],
        check=True,
    )  # fmt: skip
    return tmp_path


def test_untracked_files_do_not_make_the_code_dirty(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    (repo / "notes.log").write_text("ops log")
    (repo / "ignored").mkdir()
    (repo / "ignored" / "x").write_text("x")
    _, dirty, untracked = git_state(repo)
    assert dirty is False
    assert untracked == ["notes.log"]


def test_tracked_change_is_dirty(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    (repo / "a.py").write_text("x = 2\n")
    _, dirty, _ = git_state(repo)
    assert dirty is True
