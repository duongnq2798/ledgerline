"""Single-instance lock on the validator's data dir (review I4).

Two validator processes on one data dir would both run the due round, both commit (different)
field-3 values for it on chain, race on `rounds/index.json` and may both `set_weights`.
`ledgerline validator init` and `validator run` (`--once` and forever) therefore hold an
exclusive OS lock on `data_dir/.lock` for their whole lifetime; a second process fails at once.

The OS drops the lock when its holder exits, however it exits (crash, SIGKILL), so a stale lock
file is harmless and needs no cleanup. POSIX uses `flock`; Windows (dev box) locks one byte with
`msvcrt.locking`. The file also holds the holder's pid, for the error message only.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Self

LOCK_NAME = ".lock"
_WIN_OFFSET = 4096  # Windows locks are mandatory: lock a byte past the pid so it stays readable


class DataDirLocked(RuntimeError):
    """Another process holds the data dir."""


def _try_lock(fd: int) -> None:
    if sys.platform == "win32":
        import msvcrt

        os.lseek(fd, _WIN_OFFSET, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)  # raises OSError when held elsewhere
    else:
        import fcntl

        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)  # raises OSError (EWOULDBLOCK) if held


def _unlock(fd: int) -> None:
    if sys.platform == "win32":
        import msvcrt

        os.lseek(fd, _WIN_OFFSET, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
    else:
        import fcntl

        fcntl.flock(fd, fcntl.LOCK_UN)


class DataDirLock:
    def __init__(self, data_dir: Path) -> None:
        self.path = Path(data_dir) / LOCK_NAME
        self._fd: int | None = None

    def acquire(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            _try_lock(fd)
        except OSError:
            os.close(fd)
            raise DataDirLocked(
                f"another ledgerline validator process (pid {self.holder()}) holds "
                f"{self.path.parent}; stop it first (e.g. `supervisorctl ... stop validator`). "
                "Two processes on one data dir would commit conflicting rounds.") from None
        os.lseek(fd, 0, os.SEEK_SET)
        os.write(fd, f"{os.getpid()}\n".ljust(16).encode())  # fixed width: no stale digits
        self._fd = fd

    def holder(self) -> str:
        try:
            pid = self.path.read_bytes()[:16].decode("ascii").strip()
        except (OSError, ValueError):
            return "unknown"
        return pid if pid.isdigit() else "unknown"

    def release(self) -> None:
        if self._fd is None:
            return
        fd, self._fd = self._fd, None
        try:
            _unlock(fd)
        finally:
            os.close(fd)

    def __enter__(self) -> Self:
        self.acquire()
        return self

    def __exit__(self, *exc: object) -> None:
        self.release()
