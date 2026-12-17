"""The bot's ssh-agent: holds only the bot's signing key, so the sandbox's ssh-agent kit
never sees the user's own keys. sbx connects to it from sandboxes created while it ran
at this socket; it is started again here when it is gone."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from dotcli.core import proc
from dotcli.core.errors import DotError
from dotcli.sb import secret, state


def socket() -> Path:
    return state.home() / "bot-agent.sock"


def _list(sock: Path) -> int:
    """``ssh-add -l``: 0 with keys, 1 without, 2 when no agent answers."""
    return subprocess.run(
        ["ssh-add", "-l"],
        env={**os.environ, "SSH_AUTH_SOCK": str(sock)},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    ).returncode


def ensure(key_ref: str, account: str) -> Path:
    """The socket of an agent that holds the key ``key_ref`` names, read with ``account``."""
    sock = socket()
    answer = _list(sock)
    if answer == 2:
        sock.unlink(missing_ok=True)
        started = proc.capture(["ssh-agent", "-s", "-a", str(sock)], check=False, stderr=True)
        if started.returncode != 0:
            raise DotError(f"could not start the bot's ssh-agent: {started.stderr.strip()}")
        for part in started.stdout.split(";"):
            name, _, value = part.strip().partition("=")
            if name == "SSH_AGENT_PID":
                (state.home() / "bot-agent.pid").write_text(value + "\n")
        answer = 1
    if answer == 1:
        key = secret.read(key_ref, account).rstrip("\n") + "\n"
        added = subprocess.run(
            ["ssh-add", "-q", "-"],
            env={**os.environ, "SSH_AUTH_SOCK": str(sock)},
            input=key,
            text=True,
            capture_output=True,
            check=False,
        )
        if added.returncode != 0:
            raise DotError(f"the bot's signing key from {key_ref} was refused by ssh-add")
    return sock
