from __future__ import annotations

import json
import stat
from pathlib import Path

import pytest

from dotcli.ai import links, topsoil
from tests.ai.conftest import MakeTarget, write

MARK = "<!-- Rendered by the dotfiles installer from ai/rules/"


def test_skill_tree_uses_real_dirs_and_file_links(
    root: Path, home: Path, make_target: MakeTarget
) -> None:
    write(root / "ai/skills/alpha/examples/note.md", "note\n")
    dest = home / ".topsoil/skills"
    target = make_target("topsoil")
    links.sync_skill_tree(target, root / "ai/skills", dest)

    skill = dest / "alpha"
    assert skill.is_dir() and not skill.is_symlink()
    assert (skill / "SKILL.md").is_symlink()
    assert (skill / "SKILL.md").resolve() == (root / "ai/skills/alpha/SKILL.md").resolve()
    assert (skill / "examples").is_dir() and not (skill / "examples").is_symlink()
    assert (skill / "examples/note.md").is_symlink()
    assert not (dest / "synced").exists()

    before = list(target.changes.entries)
    links.sync_skill_tree(target, root / "ai/skills", dest)
    assert target.changes.entries == before


def test_skill_tree_drops_stale_links_and_empty_dirs(
    root: Path, home: Path, make_target: MakeTarget
) -> None:
    dest = home / ".topsoil/skills"
    target = make_target("topsoil")
    links.sync_skill_tree(target, root / "ai/skills", dest)
    (root / "ai/skills/beta/SKILL.md").unlink()
    (root / "ai/skills/beta").rmdir()
    links.sync_skill_tree(target, root / "ai/skills", dest)
    assert (dest / "alpha/SKILL.md").is_symlink()
    assert not (dest / "beta").exists()


def test_skill_tree_leaves_an_unmanaged_file(
    root: Path, home: Path, make_target: MakeTarget, capsys: pytest.CaptureFixture[str]
) -> None:
    dest = home / ".topsoil/skills/alpha"
    write(dest / "SKILL.md", "mine\n")
    target = make_target("topsoil")
    links.sync_skill_tree(target, root / "ai/skills", home / ".topsoil/skills")
    assert (dest / "SKILL.md").read_text() == "mine\n"
    assert not (dest / "SKILL.md").is_symlink()
    assert "Path already exists, skipping" in capsys.readouterr().err


def test_instructions_include_rules_and_the_env_file(
    root: Path, home: Path, make_target: MakeTarget
) -> None:
    target = make_target("topsoil")
    topsoil.render_instructions(target)
    text = (home / ".topsoil/TOPSOIL.md").read_text()
    assert text.startswith(MARK)
    assert "@" not in MARK
    assert f"@{target.tilde(root / 'ai/rules/common/one.md')}" in text
    assert f"@{target.tilde(root / 'ai/rules/common/two.md')}" in text
    assert text.rstrip().endswith("@~/.topsoil/AGENTS.md")
    assert stat.S_IMODE((home / ".topsoil/TOPSOIL.md").stat().st_mode) == 0o644
    before = list(target.changes.entries)
    topsoil.render_instructions(target)
    assert target.changes.entries == before


def test_instructions_skip_a_duplicate_rule_name(
    root: Path, home: Path, make_target: MakeTarget, capsys: pytest.CaptureFixture[str]
) -> None:
    write(root / "ai/rules/work/one.md", "# Work one\n")
    topsoil.render_instructions(make_target("topsoil"))
    text = (home / ".topsoil/TOPSOIL.md").read_text()
    assert text.count("one.md") == 1
    assert "Rule name collision, skipping" in capsys.readouterr().err


def test_instructions_refuse_an_unmanaged_file(
    home: Path, make_target: MakeTarget, capsys: pytest.CaptureFixture[str]
) -> None:
    write(home / ".topsoil/TOPSOIL.md", "my notes\n")
    topsoil.render_instructions(make_target("topsoil"))
    assert (home / ".topsoil/TOPSOIL.md").read_text() == "my notes\n"
    assert "Path already exists, skipping" in capsys.readouterr().err


def test_settings_merge_hooks_and_secret_denies(
    root: Path, home: Path, make_target: MakeTarget
) -> None:
    settings = home / ".topsoil/settings.json"
    write(
        settings,
        json.dumps(
            {
                "permissions": {"allow": ["Bash(git status)"], "deny": ["Read(~/.netrc)"]},
                "hooks": {
                    "Stop": [
                        {
                            "hooks": [
                                {"type": "command", "command": "/opt/mine.sh"},
                                {
                                    "type": "command",
                                    "command": f"{root}/ai/hooks/old.sh",
                                },
                            ]
                        }
                    ]
                },
            }
        ),
    )
    target = make_target("topsoil")
    topsoil.ensure_settings(target)
    data = json.loads(settings.read_text())
    hooks = f"{root}/ai/hooks"
    assert data["permissions"]["allow"] == ["Bash(git status)"]
    assert data["permissions"]["deny"] == [
        "Read(~/.netrc)",
        "Read(~/.ssh/**)",
        "Read(~/.aws/**)",
        "Read(~/.config/op/**)",
    ]
    stop = data["hooks"]["Stop"]
    assert stop[0]["hooks"] == [{"type": "command", "command": "/opt/mine.sh"}]
    assert [h["command"] for h in stop[1]["hooks"]] == [
        f"{hooks}/stop_notify.sh",
        f"{hooks}/session_state.sh idle",
        f"{hooks}/issue_close_gate.sh",
    ]
    assert data["hooks"]["PreToolUse"][0]["matcher"] == "ask_user"
    assert data["hooks"]["Notification"][0]["matcher"] == "permission_prompt|elicitation_dialog"
    assert stat.S_IMODE(settings.stat().st_mode) == 0o600
    before = list(target.changes.entries)
    topsoil.ensure_settings(target)
    assert target.changes.entries == before


def test_config_attribution_keeps_connection_settings(home: Path, make_target: MakeTarget) -> None:
    config = home / ".topsoil/config.json"
    write(
        config,
        json.dumps(
            {
                "region": "us-east-1",
                "profile": "personal",
                "modelId": "mine",
                "attribution": {"commit": "keep-me", "pr": "old"},
            }
        ),
    )
    target = make_target("topsoil")
    topsoil.ensure_config(target)
    data = json.loads(config.read_text())
    assert data["region"] == "us-east-1"
    assert data["profile"] == "personal"
    assert data["modelId"] == "mine"
    assert data["attribution"] == {"commit": "", "pr": ""}
    assert stat.S_IMODE(config.stat().st_mode) == 0o600
    before = list(target.changes.entries)
    topsoil.ensure_config(target)
    assert target.changes.entries == before


def test_install_is_idempotent(root: Path, home: Path, make_target: MakeTarget) -> None:
    target = make_target("topsoil")
    topsoil.install(target)
    assert (home / ".topsoil/skills/alpha/SKILL.md").is_symlink()
    assert (home / ".topsoil/TOPSOIL.md").is_file()
    assert (home / ".topsoil/settings.json").is_file()
    assert (home / ".topsoil/config.json").is_file()
    assert not (home / ".topsoil/agents").exists()
    before = list(target.changes.entries)
    topsoil.install(target)
    assert target.changes.entries == before
