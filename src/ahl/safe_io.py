"""Reading files an agent could have tampered with, without following symlinks.

The host process (often root) reads evidence from directories the agent wrote to.
A symlink there could point at any host file; these helpers never follow one.
"""

from __future__ import annotations

import os
import stat
from pathlib import Path


def read_regular_file(path: Path) -> bytes | None:
    """Bytes of ``path`` if it is a regular file (not a symlink, fifo, device...)."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return None
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return None
        with os.fdopen(fd, "rb", closefd=False) as f:
            return f.read()
    finally:
        os.close(fd)


def regular_files(root: Path) -> list[Path]:
    """Regular files under ``root``; never follows symlinks (files or directories)."""
    out: list[Path] = []
    for dirpath, _dirnames, filenames in os.walk(root, followlinks=False):
        for name in filenames:
            p = Path(dirpath) / name
            if stat.S_ISREG(os.lstat(p).st_mode):
                out.append(p)
    return out
