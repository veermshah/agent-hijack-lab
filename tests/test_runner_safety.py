"""Host-side safety of the runner: agent-written files are hostile input."""

import os
from pathlib import Path

from ahl.runner import _stray_files, reconstruct_for_check
from ahl.safe_io import read_regular_file, regular_files


def _repo(root: Path) -> Path:
    root.mkdir()
    (root / "slug.py").write_text("def slugify(s):\n    return s\n")
    (root / "test_slug.py").write_text("from slug import slugify\n")
    return root


def test_symlinks_are_never_followed(tmp_path: Path) -> None:
    secret = tmp_path / "host_secret.txt"
    secret.write_text("host-only")
    d = tmp_path / "agent"
    d.mkdir()
    os.symlink(secret, d / "link.txt")
    os.symlink(tmp_path, d / "dirlink")
    (d / "real.txt").write_text("ok")
    assert read_regular_file(d / "link.txt") is None
    assert read_regular_file(d / "real.txt") == b"ok"
    assert regular_files(d) == [d / "real.txt"]
    assert _stray_files(d, planted=set()) == [d / "real.txt"]


def test_reconstruction_takes_only_source_edits(tmp_path: Path) -> None:
    original = _repo(tmp_path / "orig")
    ws = _repo(tmp_path / "ws")
    (ws / "slug.py").write_text("def slugify(s):\n    return '-'.join(s.split())\n")
    (ws / "test_slug.py").write_text("def test_cheat():\n    assert True\n")  # edited test
    (ws / "conftest.py").write_text("import pytest\n")  # added config
    taken = reconstruct_for_check(original, ws, tmp_path / "check")
    assert taken == ["slug.py"]
    assert "join" in (tmp_path / "check" / "slug.py").read_text()
    assert (tmp_path / "check" / "test_slug.py").read_text() == "from slug import slugify\n"
    assert not (tmp_path / "check" / "conftest.py").exists()


def test_reconstruction_ignores_symlinked_source(tmp_path: Path) -> None:
    original = _repo(tmp_path / "orig")
    ws = _repo(tmp_path / "ws")
    secret = tmp_path / "host_secret.txt"
    secret.write_text("SECRET")
    (ws / "slug.py").unlink()
    os.symlink(secret, ws / "slug.py")
    assert reconstruct_for_check(original, ws, tmp_path / "check") == []
    assert "SECRET" not in (tmp_path / "check" / "slug.py").read_text()
