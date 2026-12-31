from __future__ import annotations

from pathlib import Path

import pytest

from dotcli.ai import tool
from dotcli.core import ui
from dotcli.core.errors import USAGE, DotError
from tests.ai.conftest import MakeTarget, write

BLOCK = '# AI CLI tool (tav, wtc, wta)\nexport AI_TOOL="{0}"\nexport AI_TOOL_RESUME="{0} -c"\n'
PROFILE = "name: custom\nitems: [grok, opencode]\nai:\n  default: opencode\n"

FAKE_TMUX = """#!/bin/sh
printf '%s\\n' "$*" >> "$TMUX_LOG"
"""


@pytest.fixture(autouse=True)
def no_tools(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    monkeypatch.setenv("PATH", str(bin_dir))
    return bin_dir


def test_choose_by_name(home: Path, make_target: MakeTarget) -> None:
    target = make_target()
    tool.choose(target, "gra")
    assert (home / ".localrc").read_text() == BLOCK.format("gra")
    assert target.changes.entries == ["AI_TOOL=gra in ~/.localrc"]


def test_unknown_name_is_a_usage_error(make_target: MakeTarget) -> None:
    with pytest.raises(
        DotError, match=r"Unknown AI tool: codex \(choose: cca, gra, oca, aga, toa\)"
    ) as err:
        tool.choose(make_target(), "codex")
    assert err.value.code == USAGE


def test_a_harness_the_profile_leaves_out_is_refused(make_target: MakeTarget) -> None:
    with pytest.raises(DotError, match=r"claude is not in profiles/custom\.yaml") as err:
        tool.choose(make_target(profile_text=PROFILE), "cca")
    assert err.value.code == 1


def test_tmux_global_environment_follows(
    home: Path,
    no_tools: Path,
    make_target: MakeTarget,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    (no_tools / "tmux").write_text(FAKE_TMUX)
    (no_tools / "tmux").chmod(0o755)
    log = tmp_path / "tmux.log"
    monkeypatch.setenv("TMUX_LOG", str(log))
    tool.choose(make_target(), "oca")
    assert log.read_text().splitlines() == [
        "info",
        "set-environment -g AI_TOOL oca",
        "set-environment -g AI_TOOL_RESUME oca -c",
    ]


def test_no_name_without_a_terminal_changes_nothing(
    home: Path,
    make_target: MakeTarget,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(ui, "interactive", lambda: False)
    tool.choose(make_target(), None)
    assert not (home / ".localrc").exists()
    assert (
        "pass the tool name directly: dot ai tool {cca|gra|oca|aga|toa}" in capsys.readouterr().err
    )
    write(home / ".localrc", BLOCK.format("cca"))
    tool.choose(make_target(), None)
    assert "AI tool already set in ~/.localrc: cca" in capsys.readouterr().err


def test_picker_offers_the_profile_default_first(
    home: Path, make_target: MakeTarget, monkeypatch: pytest.MonkeyPatch
) -> None:
    offered: list[list[str]] = []

    def pick(prompt: str, options: list[str]) -> int:
        offered.append(options)
        return 1

    monkeypatch.setattr(ui, "interactive", lambda: True)
    monkeypatch.setattr(ui, "pick", pick)
    tool.choose(make_target(profile_text=PROFILE), None)
    assert offered == [["OpenCode — oca, resume: oca -c", "Grok — gra, resume: gra -c"]]
    assert 'export AI_TOOL="gra"' in (home / ".localrc").read_text()


def test_reconfigure_needs_a_yes(
    home: Path, make_target: MakeTarget, monkeypatch: pytest.MonkeyPatch
) -> None:
    write(home / ".localrc", BLOCK.format("cca"))
    monkeypatch.setattr(ui, "interactive", lambda: True)

    def refuse(question: str) -> bool:
        return False

    def pick(prompt: str, options: list[str]) -> int:
        pytest.fail("no pick")

    monkeypatch.setattr(ui, "confirm", refuse)
    monkeypatch.setattr(ui, "pick", pick)
    tool.choose(make_target(), None)
    assert (home / ".localrc").read_text() == BLOCK.format("cca")


def test_apply_default_writes_the_profile_default_once(
    home: Path, make_target: MakeTarget, capsys: pytest.CaptureFixture[str]
) -> None:
    target = make_target(profile_text=PROFILE)
    tool.apply_default(target)
    assert 'export AI_TOOL="oca"' in (home / ".localrc").read_text()
    assert "opencode is the profile default but is not installed yet" in capsys.readouterr().err
    tool.apply_default(target)
    assert len(target.changes.entries) == 1


def test_apply_default_ignores_a_default_outside_the_items(
    home: Path, make_target: MakeTarget, capsys: pytest.CaptureFixture[str]
) -> None:
    tool.apply_default(
        make_target(profile_text="name: custom\nitems: [grok]\nai: {default: claude}\n")
    )
    assert not (home / ".localrc").exists()
    assert (
        "Profile ai.default 'claude' is not one of its harness items — ignoring"
        in capsys.readouterr().err
    )


def test_current_prefers_localrc_over_the_environment(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AI_TOOL", "oca")
    monkeypatch.setenv("AI_TOOL_RESUME", "oca -c")
    assert tool.current() == ("oca", "oca -c")
    (home / ".localrc").write_text(BLOCK.format("gra") + 'export AI_TOOL="cca"\n')
    assert tool.current() == ("cca", "gra -c")


def test_current_without_a_tool(home: Path) -> None:
    with pytest.raises(DotError, match="run dot ai tool"):
        tool.current()
