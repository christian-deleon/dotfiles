from __future__ import annotations

import io
from pathlib import Path

import pytest

from dotcli.core import ui
from tests.conftest import system_path

FAKE_FZF = """#!/bin/bash
cat > "$FZF_INPUT"
printf '%s\\n' "$*" > "$FZF_ARGS"
[ -n "$FZF_CANCEL" ] && exit 130
sed -n 2p "$FZF_INPUT"
"""


@pytest.fixture
def no_fzf(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))


def test_numbered_fallback(no_fzf: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO("2\n"))
    assert ui.pick("Choose:", ["alpha", "beta", "gamma"]) == 1


def test_numbered_fallback_rejects_then_accepts(
    no_fzf: None, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO("9\nx\n3\n"))
    assert ui.pick("Choose:", ["alpha", "beta", "gamma"]) == 2
    err = capsys.readouterr().err
    assert "  1) alpha" in err
    assert "  3) gamma" in err


def test_numbered_fallback_cancel(no_fzf: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO("\n"))
    assert ui.pick("Choose:", ["alpha"]) is None
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    assert ui.pick("Choose:", ["alpha"]) is None


def test_no_options() -> None:
    assert ui.pick("Choose:", []) is None


def test_fzf_returns_the_chosen_index(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fzf = tmp_path / "fzf"
    fzf.write_text(FAKE_FZF)
    fzf.chmod(0o755)
    monkeypatch.setenv("PATH", system_path(tmp_path))
    monkeypatch.setenv("FZF_INPUT", str(tmp_path / "in"))
    monkeypatch.setenv("FZF_ARGS", str(tmp_path / "args"))
    assert ui.pick("Choose:", ["same", "same", "other"]) == 1
    assert (tmp_path / "in").read_text() == "1\tsame\n2\tsame\n3\tother\n"
    assert "Choose:" in (tmp_path / "args").read_text()
    monkeypatch.setenv("FZF_CANCEL", "1")
    assert ui.pick("Choose:", ["same", "other"]) is None


@pytest.mark.parametrize(("answer", "expected"), [("y\n", True), ("Y\n", True), ("n\n", False)])
def test_confirm(monkeypatch: pytest.MonkeyPatch, answer: str, expected: bool) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO(answer))
    assert ui.confirm("Reconfigure?") is expected


def test_confirm_defaults_to_no(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    assert ui.confirm("Reconfigure?") is False


def test_ask_returns_the_line(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO("  Ada Lovelace \n"))
    assert ui.ask("Name: ") == "Ada Lovelace"
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    assert ui.ask("Name: ") == ""


def test_pick_many_numbered_keeps_defaults_on_enter(
    no_fzf: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO("\n"))
    assert ui.pick_many("Extras:", ["a", "b", "c"], selected={0, 2}) == [0, 2]


def test_pick_many_numbered_takes_a_list(no_fzf: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO("3 1\n"))
    assert ui.pick_many("Items:", ["a", "b", "c"]) == [0, 2]


def test_pick_many_numbered_none_and_cancel(no_fzf: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO("-\n"))
    assert ui.pick_many("Items:", ["a", "b"], selected={0}) == []
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    assert ui.pick_many("Items:", ["a", "b"]) is None


FAKE_FZF_MULTI = """#!/bin/bash
cat > "$FZF_INPUT"
printf '%s\\n' "$*" > "$FZF_ARGS"
sed -n '1p;3p' "$FZF_INPUT"
"""


def test_pick_many_fzf_preselects(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fzf = tmp_path / "fzf"
    fzf.write_text(FAKE_FZF_MULTI)
    fzf.chmod(0o755)
    monkeypatch.setenv("PATH", system_path(tmp_path))
    monkeypatch.setenv("FZF_INPUT", str(tmp_path / "in"))
    monkeypatch.setenv("FZF_ARGS", str(tmp_path / "args"))
    assert ui.pick_many("Items:", ["a", "b", "c"], selected={1}) == [0, 2]
    args = (tmp_path / "args").read_text()
    assert "--multi" in args
    assert "load:pos(2)+select+first" in args
