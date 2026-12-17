"""The bot's ssh-agent: a real ssh-agent at dot's socket, holding only the bot's key.

Each test's agents live under the scratch HOME and are killed by the pid they recorded;
the session's own SSH_AUTH_SOCK is never read or set.
"""

from __future__ import annotations

import contextlib
import os
import shutil
import signal
import subprocess
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from dotcli.core.errors import DotError
from dotcli.sb import botagent, secret, state
from tests.conftest import system_path

REF = "op://Agents/bot/private key"
ACCOUNT = "personal"


@dataclass
class BotKey:
    """The bot's key as the secret ``REF`` names, and each ref read so far."""

    private: str
    fingerprint: str
    reads: list[str] = field(default_factory=list[str])
    agents: list[int] = field(default_factory=list[int])
    """Pids of agents to kill at the end, beyond the one recorded last."""


def _keygen(folder: Path, name: str) -> tuple[str, str]:
    """A new ed25519 key: its private half and its fingerprint."""
    key = folder / name
    subprocess.run(
        ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", name, "-f", str(key)], check=True
    )
    listed = subprocess.run(
        ["ssh-keygen", "-l", "-f", str(key)], check=True, capture_output=True, text=True
    )
    return key.read_text(), listed.stdout.split()[1]


def _ssh_add(sock: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["ssh-add", *args],
        env={"PATH": os.environ["PATH"], "SSH_AUTH_SOCK": str(sock)},
        capture_output=True,
        text=True,
        check=False,
    )


def _held(sock: Path) -> list[str]:
    """The fingerprints the agent at ``sock`` holds."""
    done = _ssh_add(sock, "-l")
    assert done.returncode in (0, 1), done.stderr
    return [line.split()[1] for line in done.stdout.splitlines()] if done.returncode == 0 else []


def _recorded_pid() -> int:
    return int((state.home() / "bot-agent.pid").read_text())


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def _kill(pid: int, sig: signal.Signals = signal.SIGTERM) -> None:
    with contextlib.suppress(ProcessLookupError):
        os.kill(pid, sig)
    deadline = time.monotonic() + 5
    while _alive(pid) and time.monotonic() < deadline:
        time.sleep(0.05)


@pytest.fixture
def bot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[BotKey]:
    if shutil.which("ssh-agent") is None or shutil.which("ssh-add") is None:
        pytest.skip("OpenSSH is not installed")
    monkeypatch.delenv("SSH_AGENT_PID", raising=False)
    monkeypatch.setenv("PATH", system_path())
    folder = tmp_path / "keys"
    folder.mkdir()
    key = BotKey(*_keygen(folder, "bot"))

    def read(ref: str, account: str) -> str:
        assert account == ACCOUNT
        key.reads.append(ref)
        return key.private

    monkeypatch.setattr(secret, "read", read)
    try:
        yield key
    finally:
        if (state.home() / "bot-agent.pid").exists():
            key.agents.append(_recorded_pid())
        if shutil.which("pgrep"):
            # Agents a broken ensure() started without recording them.
            listed = subprocess.run(
                ["pgrep", "-f", f"ssh-agent .*{botagent.socket()}"], capture_output=True, text=True
            )
            key.agents += [int(pid) for pid in listed.stdout.split()]
        for pid in key.agents:
            _kill(pid)


def test_starts_an_agent_holding_only_the_bot_key(bot: BotKey) -> None:
    sock = botagent.ensure(REF, ACCOUNT)
    assert sock == state.home() / "bot-agent.sock"
    assert _alive(_recorded_pid())
    assert _held(sock) == [bot.fingerprint]
    assert bot.reads == [REF]


def test_a_running_agent_with_the_key_is_left_alone(bot: BotKey) -> None:
    sock = botagent.ensure(REF, ACCOUNT)
    pid = _recorded_pid()
    assert botagent.ensure(REF, ACCOUNT) == sock
    assert _recorded_pid() == pid
    assert _held(sock) == [bot.fingerprint]
    assert bot.reads == [REF]


def test_an_emptied_agent_gets_the_key_again(bot: BotKey) -> None:
    sock = botagent.ensure(REF, ACCOUNT)
    pid = _recorded_pid()
    assert _ssh_add(sock, "-D").returncode == 0
    botagent.ensure(REF, ACCOUNT)
    assert _recorded_pid() == pid
    assert _held(sock) == [bot.fingerprint]
    assert bot.reads == [REF, REF]


def test_an_agent_that_died_is_replaced_despite_its_stale_socket(bot: BotKey) -> None:
    sock = botagent.ensure(REF, ACCOUNT)
    first = _recorded_pid()
    _kill(first, signal.SIGKILL)
    assert sock.exists()
    botagent.ensure(REF, ACCOUNT)
    assert _recorded_pid() != first
    assert _alive(_recorded_pid())
    assert _held(sock) == [bot.fingerprint]


def test_a_key_ssh_add_refuses_is_an_error(bot: BotKey) -> None:
    bot.private = "not a key"
    with pytest.raises(DotError, match="refused by ssh-add"):
        botagent.ensure(REF, ACCOUNT)
    assert _held(botagent.socket()) == []


def test_an_agent_that_does_not_start_is_an_error(
    bot: BotKey, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = tmp_path / "fake-ssh"
    fake.mkdir()
    agent = fake / "ssh-agent"
    agent.write_text("#!/bin/sh\necho 'bind: Address already in use' >&2\nexit 1\n")
    agent.chmod(0o755)
    monkeypatch.setenv("PATH", system_path(fake))
    with pytest.raises(DotError, match="Address already in use"):
        botagent.ensure(REF, ACCOUNT)
    assert bot.reads == []
