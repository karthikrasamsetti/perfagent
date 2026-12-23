"""A private key file that only this user can read, created once and safely.

``load_or_create(path, generate, check)`` returns the file's bytes. It refuses, with
``OSError`` or ``ValueError``:

- a folder that is not a real folder of this user, or that others may write to;
- a file that is a symbolic link, not a regular file, not owned by this user, or readable
  or writable by group or others;
- contents that ``check`` rejects.

A missing file is written to a private temporary file in the same folder and then linked
into place, so two processes starting together agree on one key: the loser of the race
reads the winner's file. The folder is created with mode 0700.
"""

from __future__ import annotations

import os
import stat
import tempfile
from collections.abc import Callable
from pathlib import Path

MAX_BYTES = 4096


def _check_folder(folder: Path) -> None:
    info = folder.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_mode & 0o022 or info.st_uid != os.getuid():
        raise ValueError("The key folder must be a private folder of this user.")


def _create(path: Path, generate: Callable[[], bytes]) -> None:
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".tmp-", delete=True) as candidate:
            candidate.write(generate())
            candidate.flush()
            os.fsync(candidate.fileno())
            os.link(candidate.name, path)
    except FileExistsError:
        pass  # another process made it first; read theirs


def _read(path: Path) -> bytes:
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077 or info.st_uid != os.getuid():
            raise ValueError("The key file must be a regular file only this user can read.")
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("The key file is too large.")
    return data


def load_or_create(path: Path, generate: Callable[[], bytes], check: Callable[[bytes], object]) -> bytes:
    """The key file's bytes, after making it if it does not exist yet. See the module notes."""
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    _check_folder(path.parent)
    if not os.path.lexists(path):
        _create(path, generate)
    data = _read(path)
    check(data)
    return data
