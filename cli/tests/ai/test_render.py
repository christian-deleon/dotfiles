"""Rendering whole harness homes, as the host handlers and a sandbox guest do."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from dotcli.ai import install, opencode
from dotcli.core import op
from tests.ai.conftest import write


@pytest.fixture
def quiet_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    empty = tmp_path / "nobin"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    monkeypatch.setattr(opencode, "_reload_pending", False)
    op.reset()


def test_render_home_into_another_root_without_mcp(
    root: Path, home: Path, tmp_path: Path, quiet_path: None
) -> None:
    guest = tmp_path / "guest"
    write(guest / ".config/opencode/opencode.json.tpl", "{}")
    target = install.render_home(
        guest, ("claude", "grok", "opencode", "antigravity"), root=root, mcp=False
    )
    assert not target.live
    assert (guest / ".claude/skills/alpha").is_symlink()
    assert (guest / ".grok/config.toml").is_file()
    assert "agent" in json.loads((guest / ".config/opencode/opencode.json").read_text())
    assert (guest / ".gemini/config/rules/one.md").is_file()
    assert not (guest / ".claude.json").exists()
    assert not (guest / ".cache").exists()
    assert (guest / ".local/state/dotfiles/ai-models.json").is_file()
    assert not (home / ".claude").exists()
    assert not (home / ".local").exists()
    assert not opencode.reload_pending()

    again = install.render_home(
        guest, ("claude", "grok", "opencode", "antigravity"), root=root, mcp=False
    )
    assert again.changes.entries == []


def test_render_home_with_mcp(root: Path, tmp_path: Path, quiet_path: None) -> None:
    guest = tmp_path / "guest"
    target = install.render_home(guest, ("claude",), root=root, mcp=True)
    assert "docker" in json.loads((guest / ".claude.json").read_text())["mcpServers"]
    assert "updated Claude MCP servers" in target.changes.entries


def test_only_the_targets_harnesses_are_installed(
    root: Path, tmp_path: Path, quiet_path: None
) -> None:
    guest = tmp_path / "guest"
    install.render_home(guest, ("grok",), root=root)
    assert not (guest / ".claude").exists()
    assert (guest / ".grok").is_dir()


def test_host_handlers_follow_the_active_profile(
    root: Path, home: Path, quiet_path: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    write(root / "profiles/custom.yaml", "name: custom\nitems: [grok]\n")
    monkeypatch.setenv("DOTFILES_DIR", str(root))
    monkeypatch.setenv("DOTFILES_PROFILE", "custom")
    monkeypatch.delenv("DOTFILES_PROFILE_FROM_STATE", raising=False)
    install.install_claude()
    assert not (home / ".claude").exists()
    install.install_grok()
    assert (home / ".grok/skills/alpha").is_symlink()
    install.generate_mcp_configs()
    assert "[mcp_servers.docker]" in (home / ".grok/config.toml").read_text()
