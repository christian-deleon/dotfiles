from __future__ import annotations

from pathlib import Path

import pytest

from dotcli.core import tmux
from tests.conftest import TmuxServer


def test_window_options_round_trip(tmux_server: TmuxServer, tmp_path: Path) -> None:
    pane = tmux_server.pane("sleep 60", tmp_path)
    assert tmux.option(pane, "@ai_title") == ""
    assert tmux.set_option(pane, "@ai_title", "#12 fix it")
    assert tmux.option(pane, "@ai_title") == "#12 fix it"
    assert tmux_server("show-options", "-wqv", "-t", pane, "@ai_title") == "#12 fix it"
    assert tmux.unset_option(pane, "@ai_title")
    assert tmux.option(pane, "@ai_title") == ""


def test_pane_options_use_the_pane_scope(tmux_server: TmuxServer, tmp_path: Path) -> None:
    pane = tmux_server.pane("sleep 60", tmp_path)
    assert tmux.set_option(pane, "@ai_state", "idle", scope="p")
    assert tmux_server("show-options", "-pqv", "-t", pane, "@ai_state") == "idle"
    assert tmux.option(pane, "@ai_state") == ""
    assert tmux.option(pane, "@ai_state", scope="p") == "idle"


def test_panes_lists_every_pane_with_its_fields(tmux_server: TmuxServer, tmp_path: Path) -> None:
    pane = tmux_server.pane("sleep 60", tmp_path, ai_wt=str(tmp_path), ai_title="a\\tb")
    rows = tmux.panes(["#{pane_id}", "#{@ai_wt}", "#{@ai_state}"])
    assert rows is not None
    assert [pane, str(tmp_path), ""] in rows
    assert len(rows) == 2


def test_without_a_server(tmux_absent: Path) -> None:
    assert tmux.panes(["#{pane_id}"]) is None
    assert tmux.output("display-message", "-p", "x") is None
    assert not tmux.run("set-option", "-g", "@x", "1")
    assert tmux.option("%1", "@ai_wt") == ""


def test_without_tmux_installed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    assert not tmux.installed()
    assert tmux.panes(["#{pane_id}"]) is None
    assert not tmux.run("info")
