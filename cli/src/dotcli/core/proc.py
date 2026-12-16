"""Running other programs. Always argv lists; a shell string only where one is unavoidable."""

from __future__ import annotations

import os
import shutil
import subprocess
from collections.abc import Mapping, Sequence
from pathlib import Path

type Cmd = Sequence[str | Path]


def _env(extra: Mapping[str, str] | None) -> dict[str, str] | None:
    if not extra:
        return None
    env = dict(os.environ)
    env.update(extra)
    return env


def run(
    cmd: Cmd,
    *,
    cwd: Path | str | None = None,
    env: Mapping[str, str] | None = None,
    check: bool = True,
    input: str | None = None,
    timeout: float | None = None,
) -> int:
    """Run with inherited stdout/stderr; return the exit code."""
    result = subprocess.run(
        [str(c) for c in cmd],
        cwd=cwd,
        env=_env(env),
        check=check,
        text=True,
        input=input,
        timeout=timeout,
    )
    return result.returncode


def capture(
    cmd: Cmd,
    *,
    cwd: Path | str | None = None,
    env: Mapping[str, str] | None = None,
    check: bool = True,
    input: str | None = None,
    timeout: float | None = None,
    stderr: bool = False,
    errors: str | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run and collect stdout (and stderr when ``stderr``); stderr otherwise passes through.
    ``errors`` is how undecodable output is handled, strict by default."""
    return subprocess.run(
        [str(c) for c in cmd],
        cwd=cwd,
        env=_env(env),
        check=check,
        text=True,
        errors=errors,
        input=input,
        timeout=timeout,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE if stderr else None,
    )


def output(cmd: Cmd, **kwargs: object) -> str:
    """stdout of a command that must succeed, without its trailing newline."""
    return capture(cmd, **kwargs).stdout.rstrip("\n")  # type: ignore[arg-type]


def ok(cmd: Cmd, *, cwd: Path | str | None = None, env: Mapping[str, str] | None = None) -> bool:
    """True when the command exits 0; its output is discarded."""
    result = subprocess.run(
        [str(c) for c in cmd],
        cwd=cwd,
        env=_env(env),
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return result.returncode == 0


def which(name: str) -> str | None:
    return shutil.which(name)
