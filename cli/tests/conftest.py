"""Every test runs against a scratch HOME with no tmux server, and with stubs that stop
the real harnesses, package managers and host services from running, and with the
network functions replaced by ones that fail the test. Each test starts with an empty
change recorder.

Tests that want ``/usr/bin`` tools build PATH with ``system_path``, which puts the
stubs ahead of ``/usr/bin``: harness CLIs, ``op``, ``tmux`` and the service managers
live there on real hosts, and running them would change the developer's machine.

tmux is reached only through ``tmux_server`` (a private server of its own) or
``tmux_absent`` (no server at all), never the developer's.
"""

from __future__ import annotations

import os
import secrets
import shutil
import subprocess
from collections.abc import Iterator
from dataclasses import dataclass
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
    for var in list(os.environ):
        if var.startswith("GIT_CONFIG"):
            monkeypatch.delenv(var, raising=False)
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


def _tool_on(path: Path, name: str, body: str) -> None:
    tool = path / name
    tool.write_text(f"#!/bin/sh\n{body}\n")
    tool.chmod(0o755)


@pytest.fixture
def tmux_absent(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A tmux that finds no server, first on PATH. Returns its folder."""
    folder = tmp_path_factory.mktemp("no-tmux")
    _tool_on(folder, "tmux", "echo 'no server running' >&2; exit 1")
    monkeypatch.setenv("PATH", system_path(folder))
    return folder


@dataclass(frozen=True)
class TmuxServer:
    """A private tmux server: ``tmux`` on PATH reaches only it."""

    bin_dir: Path
    socket: str

    def __call__(self, *args: str | Path) -> str:
        done = subprocess.run(
            [str(self.bin_dir / "tmux"), *map(str, args)],
            check=True,
            capture_output=True,
            text=True,
        )
        return done.stdout.rstrip("\n")

    def pane(self, command: str, cwd: Path, **options: str) -> str:
        """A new window running ``command`` in ``cwd``, with pane options set; its pane id."""
        pane = self("new-window", "-d", "-P", "-F", "#{pane_id}", "-c", cwd, command)
        for name, value in options.items():
            self("set-option", "-p", "-t", pane, f"@{name}", value)
        return pane


@pytest.fixture
def tmux_server(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TmuxServer]:
    real = shutil.which("tmux", path="/usr/local/bin:/usr/bin:/bin")
    if real is None:
        pytest.skip("tmux is not installed")
    folder = tmp_path_factory.mktemp("tmux")
    socket = f"dot-test-{secrets.token_hex(4)}"
    _tool_on(folder, "tmux", f'exec {real} -L {socket} -f /dev/null "$@"')
    monkeypatch.setenv("PATH", system_path(folder))
    server = TmuxServer(folder, socket)
    server("new-session", "-d", "-s", "test", "-x", "200", "-y", "50")
    socket_path = Path(server("display-message", "-p", "#{socket_path}"))
    try:
        yield server
    finally:
        subprocess.run([str(folder / "tmux"), "kill-server"], check=False, capture_output=True)
        socket_path.unlink(missing_ok=True)


@pytest.fixture
def stubs(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Scripts named like the harnesses (and sbx) that only wait, so ``ps`` sees a
    process with that name and its command line."""
    folder = tmp_path_factory.mktemp("stubs")
    for name in ("claude", "grok", "opencode", "agy", "topsoil", "sbx"):
        stub = folder / name
        stub.write_text("#!/bin/sh\nsleep 600\n")
        stub.chmod(0o755)
    return folder
