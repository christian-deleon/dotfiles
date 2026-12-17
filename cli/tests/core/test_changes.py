from __future__ import annotations

import json
from pathlib import Path

import pytest

from dotcli.core import changes
from dotcli.core.changes import Changes


def test_summary_lists_changes_and_phase_times() -> None:
    rec = Changes()
    rec.note("linked ~/.gitconfig")
    rec.phases.extend([("pull", 2), ("ai", 1)])
    assert rec.summary() == [
        "Summary",
        "  changed: linked ~/.gitconfig",
        "  pull 2s, ai 1s (total 3s)",
    ]


def test_summary_without_changes_says_so() -> None:
    assert Changes().summary() == ["Summary", "  No changes"]


def test_starting_a_phase_ends_the_previous_one(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = iter([10.0, 12.5, 15.0])
    monkeypatch.setattr(changes, "_now", lambda: next(clock))
    rec = Changes()
    rec.start("pull")
    rec.start("ai")
    rec.end()
    assert rec.phases == [("pull", 2), ("ai", 2)]


def test_read_file_notes_each_line(tmp_path: Path) -> None:
    file = tmp_path / "changes"
    file.write_text("installed jq\n\nlinked ~/.cargo/config.toml\n")
    rec = Changes()
    rec.read_file(file)
    assert rec.entries == ["installed jq", "linked ~/.cargo/config.toml"]


def test_run_state_round_trips(tmp_path: Path) -> None:
    rec = Changes()
    rec.note('pulled dotfiles "a" 1..2')
    rec.phases.append(("pull", 3))
    file = tmp_path / "state.json"
    rec.save(file)
    back = Changes.load(file)
    assert back.entries == rec.entries
    assert back.phases == [("pull", 3)]


def test_load_reads_the_shim_format(tmp_path: Path) -> None:
    file = tmp_path / "state.json"
    file.write_text(json.dumps({"phases": [["preflight", 0], ["pull", 4]], "changes": ["x"]}))
    back = Changes.load(file)
    assert back.phases == [("preflight", 0), ("pull", 4)]
    assert back.entries == ["x"]


def test_report_prints_the_summary(capsys: pytest.CaptureFixture[str]) -> None:
    rec = Changes()
    rec.note("installed jq")
    rec.report()
    assert capsys.readouterr().out == "\nSummary\n  changed: installed jq\n"


def test_report_inside_a_handler_hands_changes_to_the_parent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    file = tmp_path / "parent"
    file.write_text("linked ~/.x\n")
    monkeypatch.setenv("DOT_CHANGES_FILE", str(file))
    rec = Changes()
    rec.note("installed delta")
    rec.report()
    assert file.read_text() == "linked ~/.x\ninstalled delta\n"
    assert capsys.readouterr().out == ""
