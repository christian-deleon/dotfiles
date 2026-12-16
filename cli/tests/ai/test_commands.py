from __future__ import annotations

from pathlib import Path

import pytest

from dotcli.ai import opencode
from dotcli.core import op, ui
from dotcli.main import cli, run
from tests.ai.conftest import write


@pytest.fixture
def repo(root: Path, home: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    write(root / "profiles/custom.yaml", "name: custom\nitems: [claude, grok]\n")
    monkeypatch.setenv("DOTFILES_DIR", str(root))
    monkeypatch.setenv("DOTFILES_PROFILE", "custom")
    monkeypatch.delenv("DOTFILES_PROFILE_FROM_STATE", raising=False)
    agent_files = tmp_path / "agent-files"
    write(agent_files / "env/work/AGENTS.md", "work\n")
    write(agent_files / "env/home/AGENTS.md", "home\n")
    monkeypatch.setenv("DOT_AGENT_FILES", str(agent_files))
    empty = tmp_path / "nobin"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    monkeypatch.setattr(ui, "interactive", lambda: False)
    monkeypatch.setattr(opencode, "_reload_pending", False)
    op.reset()
    return root


def test_tool_by_name(repo: Path, home: Path) -> None:
    assert run(cli, ["ai", "tool", "gr"]) == 0
    assert 'export AI_TOOL="gra"' in (home / ".localrc").read_text()


def test_tool_exit_codes(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert run(cli, ["ai", "tool", "codex"]) == 64
    assert run(cli, ["ai", "tool", "oca"]) == 1
    assert "opencode is not in profiles/custom.yaml" in capsys.readouterr().err


def test_mcp_regenerates(repo: Path, home: Path) -> None:
    assert run(cli, ["ai", "mcp"]) == 0
    assert (home / ".claude.json").is_file()
    assert run(cli, ["ai", "mcp"]) == 0


def test_env_commands(repo: Path, home: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert run(cli, ["ai", "env", "list"]) == 0
    assert capsys.readouterr().out.splitlines() == ["    home", "    work"]

    assert run(cli, ["ai", "env", "link", "work"]) == 0
    assert (home / ".claude/CLAUDE.md").read_text() == "work\n"
    assert (home / ".grok/AGENTS.md").read_text() == "work\n"
    assert not (home / ".gemini").exists()

    capsys.readouterr()
    assert run(cli, ["ai", "env", "list"]) == 0
    assert "  ✓ work (linked on this machine)" in capsys.readouterr().out
    assert run(cli, ["ai", "env", "status"]) == 0
    assert "  ✓ Current env: work" in capsys.readouterr().out

    assert run(cli, ["ai", "env", "unlink"]) == 0
    assert not (home / ".claude/CLAUDE.md").is_symlink()
    assert run(cli, ["ai", "env", "link"]) == 1
