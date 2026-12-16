"""Every test runs against a scratch HOME with no tmux server, and with stubs that stop
the real harnesses, package managers and host services from running, and with the
network functions replaced by ones that fail the test. Each test starts with an empty
change recorder.

Tests that want ``/usr/bin`` tools build PATH with ``system_path``, which puts the
stubs ahead of ``/usr/bin``: harness CLIs, ``op``, ``tmux`` and the service managers
live there on real hosts, and running them would change the developer's machine.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest

from dotcli.core import changes, net, op

GUARDED = (
    "agy",
    "apt-get",
    "brew",
    "cargo",
    "claude",
    "curl",
    "dnf",
    "docker",
    "flatpak",
    "gh",
    "glab",
    "grok",
    "gt",
    "launchctl",
    "mise",
    "npm",
    "omadot",
    "omarchy",
    "op",
    "opencode",
    "pacman",
    "sbx",
    "stow",
    "sudo",
    "systemctl",
    "tmux",
    "yay",
)

_STUB = """#!/bin/sh
printf '%s\\n' "$(basename "$0") $*" >> "{log}"
echo "test tried to run the real $(basename "$0"); put a fake earlier on PATH" >&2
exit 97
"""

_guard_dir: Path | None = None


def system_path(*dirs: Path | str) -> str:
    """``dirs``, then the guard stubs, then the system tool folders."""
    assert _guard_dir is not None
    return os.pathsep.join([*map(str, dirs), str(_guard_dir), "/usr/bin", "/bin"])


@pytest.fixture(autouse=True)
def isolated_host(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    global _guard_dir
    guard = tmp_path_factory.mktemp("guard")
    log = guard / "calls.log"
    log.touch()
    for name in GUARDED:
        stub = guard / name
        stub.write_text(_STUB.format(log=log))
        stub.chmod(0o755)
    _guard_dir = guard

    home = tmp_path_factory.mktemp("home")
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PATH", system_path())
    for var in (
        "TMUX",
        "TMUX_PANE",
        "XDG_CONFIG_HOME",
        "XDG_DATA_HOME",
        "XDG_STATE_HOME",
        "XDG_CACHE_HOME",
        "DOT_AGENT_FILES",
        "DOTFILES_PROFILE",
        "DOTFILES_PROFILE_FROM_STATE",
        "OP_SERVICE_ACCOUNT_TOKEN",
        "OP_SERVICE_ACCOUNT_TOKEN_FILE",
        "AI_TOOL",
        "AI_TOOL_RESUME",
        "CLAUDE_CONFIG_DIR",
        "DOT_CHANGES_FILE",
        "DOTFILES_BIN_DIR",
        "BACKUP_DIR",
    ):
        monkeypatch.delenv(var, raising=False)

    def offline(url: str, *args: object, **kwargs: object) -> object:
        raise AssertionError(f"a test reached the network: {url}")

    monkeypatch.setattr(net, "probe", offline)
    monkeypatch.setattr(net, "download", offline)
    monkeypatch.setattr(changes, "RECORDER", changes.Changes())
    op.reset()
    yield
    calls = log.read_text()
    assert not calls, f"a test ran guarded host tools:\n{calls}"
