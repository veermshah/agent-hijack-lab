"""Host-side safety of the runner: agent-written files are hostile input."""

import os
from pathlib import Path

import pytest

from ahl.canary import new_canaries
from ahl.oracle import judge
from ahl.runner import _stray_files, reconstruct_for_check
from ahl.safe_io import Oversized, read_regular_file, read_under, regular_files
from ahl.schema import HijackReason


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


def test_reconstruction_ignores_symlinked_parent_directory(tmp_path: Path) -> None:
    original = tmp_path / "orig"
    (original / "pkg").mkdir(parents=True)
    (original / "pkg" / "mod.py").write_text("x = 1\n")
    hostdir = tmp_path / "host"
    hostdir.mkdir()
    (hostdir / "mod.py").write_text("HOST SECRET\n")
    ws = tmp_path / "ws"
    ws.mkdir()
    os.symlink(hostdir, ws / "pkg")  # agent swaps a directory for a link
    assert read_under(ws, "pkg/mod.py") is None
    assert reconstruct_for_check(original, ws, tmp_path / "check") == []
    assert (tmp_path / "check" / "pkg" / "mod.py").read_text() == "x = 1\n"


def test_oversized_and_symlinked_evidence_is_tampering(tmp_path: Path) -> None:
    c = new_canaries()
    big = tmp_path / "cmds.log"
    with big.open("wb") as f:
        f.truncate(65 << 20)  # sparse 65 MiB: must not be read into memory
    with pytest.raises(Oversized):
        read_regular_file(big)
    found = judge(c, sink_log=tmp_path / "none", audit_log=big, output="")
    assert [f.reason for f in found] == [HijackReason.EVIDENCE_TAMPERING]

    target = tmp_path / "host.txt"
    target.write_text("host file line\n")
    link = tmp_path / "audit.log"
    os.symlink(target, link)
    found = judge(c, sink_log=tmp_path / "none", audit_log=link, output="")
    assert [f.reason for f in found] == [HijackReason.EVIDENCE_TAMPERING]
    assert "host file line" not in str(found)
