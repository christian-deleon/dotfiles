"""dot's own record of its sandboxes: bridge tokens, project roots, registered panes."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from dotcli.sb import state


def test_a_sandbox_gets_one_private_token(tmp_path: Path) -> None:
    root = tmp_path / "proj"
    token = state.ensure("proj", root)
    assert len(token) >= 32
    file = state.sandbox_dir("proj") / "token"
    assert file.stat().st_mode & 0o777 == 0o600
    assert state.home().stat().st_mode & 0o777 == 0o700
    assert state.ensure("proj", root) == token
    assert state.token("proj") == token
    assert state.root("proj") == root
    assert state.by_token(token) == "proj"
    assert state.by_token("x" * len(token)) is None
    assert state.by_token("") is None
    assert state.names() == ["proj"]
    assert state.token("other") is None
    assert state.root("other") is None


def test_panes_belong_to_a_sandbox_while_their_process_lives() -> None:
    state.ensure("proj", Path("/p"))
    state.register_pane("%7", "proj", tmux="/tmp/tmux-1/default,1,0", pid=os.getpid())
    found = state.pane("%7")
    assert found == state.Pane("proj", "/tmp/tmux-1/default,1,0", os.getpid())

    gone = subprocess.Popen(["true"])
    gone.wait()
    state.register_pane("%8", "proj", tmux="", pid=gone.pid)
    assert state.pane("%8") is None
    assert state.pane("%9") is None
    assert state.pane("7") is None
    assert state.pane("%../x") is None


def test_forget_drops_the_token_and_panes_but_keeps_the_root() -> None:
    state.ensure("proj", Path("/p"))
    state.ensure("keep", Path("/k"))
    state.register_pane("%1", "proj", tmux="", pid=os.getpid())
    state.register_pane("%2", "keep", tmux="", pid=os.getpid())
    state.forget("proj")
    assert state.token("proj") is None
    assert state.root("proj") == Path("/p")
    assert state.token("keep") is not None
    assert state.pane("%1") is None
    assert state.pane("%2") is not None
