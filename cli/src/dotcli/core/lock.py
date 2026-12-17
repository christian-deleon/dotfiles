"""Exclusive locks on a lock file that is never replaced, released when the process dies."""

from __future__ import annotations

import fcntl
import time
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from dotcli.core.errors import LOCK_BUSY, DotError


@contextmanager
def held(path: Path, *, timeout: float = 5.0) -> Generator[None]:
    """Hold an exclusive flock on ``path``; exit 75 when it stays busy for ``timeout``."""
    with path.open("a") as handle:
        deadline = time.monotonic() + timeout
        while True:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise DotError(f"{path} stayed locked for {timeout:g}s", LOCK_BUSY) from None
                time.sleep(0.1)
        yield
