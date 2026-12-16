"""Errors and exit codes shared by every command."""

from __future__ import annotations

OK = 0
FAILURE = 1
USAGE = 64  # EX_USAGE: keeps 2 free for "queued"/"skipped" results
LOCK_BUSY = 75  # EX_TEMPFAIL


class DotError(Exception):
    """A failure to report as ``dot: <message>`` on stderr, exiting with ``code``."""

    def __init__(self, message: str, code: int = FAILURE) -> None:
        super().__init__(message)
        self.message = message
        self.code = code


class Exit(Exception):
    """Leave with ``code`` after the command has printed its own result."""

    def __init__(self, code: int) -> None:
        super().__init__(code)
        self.code = code
