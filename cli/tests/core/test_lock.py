from __future__ import annotations

import fcntl
import time
from pathlib import Path

import pytest

from dotcli.core import lock
from dotcli.core.errors import LOCK_BUSY, DotError


def test_held_creates_the_file_and_locks_it(tmp_path: Path) -> None:
    path = tmp_path / "lock"
    with lock.held(path), path.open("a") as other, pytest.raises(BlockingIOError):
        fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
    with path.open("a") as other:
        fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)


def test_a_lock_that_stays_busy_exits_75(tmp_path: Path) -> None:
    path = tmp_path / "lock"
    with path.open("a") as other:
        fcntl.flock(other, fcntl.LOCK_EX)
        start = time.monotonic()
        with pytest.raises(DotError) as err, lock.held(path, timeout=0.3):
            pass
        assert err.value.code == LOCK_BUSY
        assert 0.3 <= time.monotonic() - start < 2
