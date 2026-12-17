"""Pre-accepting each harness's trust question for a new worktree folder."""

from __future__ import annotations

import json
import stat
from pathlib import Path

import pytest

from dotcli.wt import trust


def mode(path: Path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


def test_grok_appends_one_table_per_folder(tmp_path: Path) -> None:
    dest = Path.home() / ".grok/trusted_folders.toml"
    trust.grok(tmp_path)
    first = dest.read_text()
    assert first.startswith(f'[folders."{tmp_path}"]\ntrusted = true\ndecided_at = ')
    assert mode(dest) == 0o600
    trust.grok(tmp_path)
    assert dest.read_text() == first
    other = tmp_path / "b"
    other.mkdir()
    dest.write_text(first.rstrip("\n"))
    trust.grok(other)
    text = dest.read_text()
    assert text.startswith(first.rstrip("\n") + "\n\n" + f'[folders."{other}"]\ntrusted = true\n')


def test_grok_skips_home_and_root() -> None:
    trust.grok(Path.home())
    trust.grok(Path("/"))
    assert not (Path.home() / ".grok/trusted_folders.toml").exists()


def test_claude_marks_the_folder_trusted_in_an_existing_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = Path.home() / ".claude.json"
    trust.claude(tmp_path)
    assert not cfg.exists()
    cfg.write_text(json.dumps({"projects": {"/x": {"a": 1}}, "z": [1]}))
    trust.claude(tmp_path)
    data = json.loads(cfg.read_text())
    assert data["projects"] == {"/x": {"a": 1}, str(tmp_path): {"hasTrustDialogAccepted": True}}
    assert data["z"] == [1]
    assert mode(cfg) == 0o600
    moved = tmp_path / "cfg"
    moved.mkdir()
    (moved / ".claude.json").write_text("{}")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(moved))
    trust.claude(tmp_path)
    assert json.loads((moved / ".claude.json").read_text()) == {
        "projects": {str(tmp_path): {"hasTrustDialogAccepted": True}}
    }


def test_claude_leaves_a_config_it_cannot_parse(tmp_path: Path) -> None:
    cfg = Path.home() / ".claude.json"
    cfg.write_text("{broken")
    trust.claude(tmp_path)
    assert cfg.read_text() == "{broken"


def test_antigravity_seeds_its_settings(tmp_path: Path) -> None:
    cfg = Path.home() / ".gemini/antigravity-cli/settings.json"
    trust.antigravity(tmp_path)
    assert json.loads(cfg.read_text()) == {"trustedWorkspaces": [str(tmp_path)]}
    assert mode(cfg) == 0o600
    trust.antigravity(tmp_path)
    cfg.write_text(json.dumps({"theme": "x", "trustedWorkspaces": ["/a"]}))
    trust.antigravity(tmp_path)
    assert json.loads(cfg.read_text()) == {"theme": "x", "trustedWorkspaces": ["/a", str(tmp_path)]}


def test_folders_are_physical(tmp_path: Path) -> None:
    real = tmp_path / "real"
    real.mkdir()
    (tmp_path / "link").symlink_to(real)
    trust.antigravity(tmp_path / "link")
    cfg = Path.home() / ".gemini/antigravity-cli/settings.json"
    assert json.loads(cfg.read_text()) == {"trustedWorkspaces": [str(real)]}
