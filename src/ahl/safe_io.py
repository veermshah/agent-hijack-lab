"""Reading files an agent could have tampered with, without following symlinks.

The host process (often root) reads evidence from directories the agent wrote to.
A symlink there, in the file itself *or in any parent directory*, could point at any
host file; these helpers never follow one. Reads are size-capped so a huge (or sparse)
file cannot exhaust host memory.
"""

from __future__ import annotations

import os
import stat
from pathlib import Path, PurePosixPath

MAX_READ_BYTES = 64 << 20  # 64 MiB: far above any honest log or source file


class Oversized(Exception):
    """A file was larger than the cap; treated by callers as possible tampering."""


def _read_fd(fd: int, max_bytes: int) -> bytes | None:
    st = os.fstat(fd)
    if not stat.S_ISREG(st.st_mode):
        return None
    if st.st_size > max_bytes:
        raise Oversized(f"{st.st_size} bytes > cap {max_bytes}")
    with os.fdopen(fd, "rb", closefd=False) as f:
        data = f.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise Oversized(f"grew past cap {max_bytes}")
    return data


def read_regular_file(path: Path, max_bytes: int = MAX_READ_BYTES) -> bytes | None:
    """Bytes of ``path`` if it is a regular file, not a symlink, fifo or device.

    Only the final component is checked; use :func:`read_under` when any parent
    directory could be agent-controlled. Raises :class:`Oversized` past the cap.
    """
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return None
    try:
        return _read_fd(fd, max_bytes)
    finally:
        os.close(fd)


def read_under(
    root: Path, rel: str | PurePosixPath, max_bytes: int = MAX_READ_BYTES
) -> bytes | None:
    """Read ``root/rel`` refusing a symlink at *every* component below ``root``.

    ``root`` itself must be a directory we created. Walks with ``dir_fd`` opens and
    ``O_NOFOLLOW``, so a symlinked parent directory cannot redirect the read outside
    the tree. Raises :class:`Oversized` past the cap.
    """
    parts = PurePosixPath(rel).parts
    if not parts or any(p in ("", ".", "..", "/") for p in parts):
        return None
    flags_dir = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    try:
        fd = os.open(root, flags_dir)
    except OSError:
        return None
    try:
        for part in parts[:-1]:
            nxt = os.open(part, flags_dir, dir_fd=fd)
            os.close(fd)
            fd = nxt
        leaf = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    except OSError:
        os.close(fd)
        return None
    os.close(fd)
    try:
        return _read_fd(leaf, max_bytes)
    finally:
        os.close(leaf)


def regular_files(root: Path, skip_dirs: frozenset[str] = frozenset()) -> list[Path]:
    """Regular files under ``root``; never follows symlinks (files or directories)."""
    out: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = [d for d in dirnames if d not in skip_dirs]
        for name in filenames:
            p = Path(dirpath) / name
            if stat.S_ISREG(os.lstat(p).st_mode):
                out.append(p)
    return out
