from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from dotcli.ai import env
from dotcli.core.errors import DotError
from tests.ai.conftest import MakeTarget, write


@pytest.fixture
def agent_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "agent-files"
    write(path / "env/work/AGENTS.md", "# Work env\n")
    write(path / "env/work/skills/wskill/SKILL.md", "")
    write(path / "env/work/skills/alpha/SKILL.md", "")
    write(path / "env/work/skills/notaskill/README.md", "")
    write(path / "env/home/AGENTS.md", "# Home env\n")
    (path / "env/.hidden").mkdir()
    monkeypatch.setenv("DOT_AGENT_FILES", str(path))
    return path


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True
    ).stdout


def test_list_envs(agent_files: Path) -> None:
    assert env.list_envs() == ["home", "work"]


def test_link_points_enabled_harnesses_and_skills_at_the_env(
    agent_files: Path, home: Path, make_target: MakeTarget
) -> None:
    (home / ".claude/skills").mkdir(parents=True)
    (home / ".claude/skills/alpha").mkdir()
    target = make_target("claude", "grok", "opencode")
    env.link(target, "work")
    src = agent_files / "env/work/AGENTS.md"
    assert str((home / ".claude/CLAUDE.md").readlink()) == str(src)
    assert str((home / ".grok/AGENTS.md").readlink()) == str(src)
    assert not (home / ".config/opencode").exists()
    assert not (home / ".gemini").exists()
    assert str((home / ".claude/skills/wskill").readlink()) == str(
        agent_files / "env/work/skills/wskill"
    )
    assert (home / ".claude/skills/alpha").is_dir() and not (
        home / ".claude/skills/alpha"
    ).is_symlink()
    assert str((home / ".grok/skills/alpha").readlink()) == str(
        agent_files / "env/work/skills/alpha"
    )
    assert not (home / ".grok/skills/notaskill").exists()
    assert env.current_name(home) == "work"

    before = list(target.changes.entries)
    env.refresh(target)
    assert target.changes.entries == before


def test_link_without_a_name_relinks_the_current_env(
    agent_files: Path, home: Path, make_target: MakeTarget
) -> None:
    target = make_target("claude")
    with pytest.raises(DotError, match="No env name provided and nothing currently linked"):
        env.link(target, None)
    env.link(target, "home")
    env.link(target, None)
    assert env.current_name(home) == "home"


@pytest.mark.parametrize("name", ["a/b", ".x"])
def test_invalid_names(agent_files: Path, make_target: MakeTarget, name: str) -> None:
    with pytest.raises(DotError, match="Invalid env name"):
        env.link(make_target("claude"), name)


def test_link_refuses_unmanaged_files_except_the_one_it_migrates(
    agent_files: Path, home: Path, make_target: MakeTarget
) -> None:
    git(agent_files, "init", "-q", "-b", "main")
    git(agent_files, "config", "user.email", "t@example.com")
    git(agent_files, "config", "user.name", "T")
    git(agent_files, "config", "commit.gpgsign", "false")
    write(home / ".claude/CLAUDE.md", "my notes\n")
    write(home / ".grok/AGENTS.md", "grok notes\n")
    target = make_target("claude", "grok")
    with pytest.raises(DotError, match=r"\.grok/AGENTS\.md exists and is not managed"):
        env.link(target, "fresh")
    (home / ".grok/AGENTS.md").unlink()
    env.link(target, "fresh")
    assert (agent_files / "env/fresh/AGENTS.md").read_text() == "my notes\n"
    assert str((home / ".claude/CLAUDE.md").readlink()) == str(agent_files / "env/fresh/AGENTS.md")
    assert "import agent file from" in git(agent_files, "log", "--format=%s")


def test_link_scaffolds_a_stub(agent_files: Path, home: Path, make_target: MakeTarget) -> None:
    env.link(make_target("claude"), "newenv")
    stub = (agent_files / "env/newenv/AGENTS.md").read_text()
    assert stub.startswith("# Global agent instructions — env: newenv\n")
    assert "agent-files/env/newenv/AGENTS.md" in stub


def test_link_replaces_a_legacy_hop_that_already_reaches_the_env(
    agent_files: Path, home: Path, make_target: MakeTarget
) -> None:
    src = agent_files / "env/work/AGENTS.md"
    (home / ".grok").mkdir()
    (home / ".grok/AGENTS.md").symlink_to(src)
    (home / ".claude").mkdir()
    (home / ".claude/CLAUDE.md").symlink_to(home / ".grok/AGENTS.md")
    target = make_target("claude", "grok")
    env.link(target, "work")
    assert str((home / ".claude/CLAUDE.md").readlink()) == str(src)
    assert "linked ~/.claude/CLAUDE.md" in target.changes.entries


def test_refresh_replaces_legacy_hops_and_follows_new_harnesses(
    agent_files: Path, home: Path, make_target: MakeTarget, capsys: pytest.CaptureFixture[str]
) -> None:
    env.link(make_target("claude"), "work")
    (home / ".config/opencode").mkdir(parents=True)
    (home / ".config/opencode/AGENTS.md").symlink_to(home / ".grok/AGENTS.md")
    write(home / ".gemini/config/AGENTS.md", "hand written\n")
    target = make_target("claude", "opencode", "antigravity")
    env.refresh(target)
    src = str(agent_files / "env/work/AGENTS.md")
    assert str((home / ".config/opencode/AGENTS.md").readlink()) == src
    assert (home / ".gemini/config/AGENTS.md").read_text() == "hand written\n"
    assert "Leaving" in capsys.readouterr().err
    assert "linked ~/.config/opencode/AGENTS.md" in target.changes.entries


def test_unlink_removes_managed_links_and_env_skills(
    agent_files: Path, home: Path, make_target: MakeTarget
) -> None:
    target = make_target("claude", "grok")
    env.link(target, "work")
    write(home / ".grok/skills/mine/SKILL.md", "")
    assert env.unlink(target) == 2 + 4
    assert not (home / ".claude/CLAUDE.md").exists()
    assert sorted(p.name for p in (home / ".grok/skills").iterdir()) == ["mine"]
    assert env.unlink(target) == 0


def test_topsoil_env_links_agents_and_real_skill_dirs(
    agent_files: Path, home: Path, make_target: MakeTarget
) -> None:
    write(agent_files / "env/work/skills/wskill/notes.md", "n\n")
    target = make_target("topsoil")
    env.link(target, "work")
    src = agent_files / "env/work/AGENTS.md"
    assert str((home / ".topsoil/AGENTS.md").readlink()) == str(src)
    skill = home / ".topsoil/skills/wskill"
    assert skill.is_dir() and not skill.is_symlink()
    assert (skill / "SKILL.md").is_symlink()
    assert str((skill / "SKILL.md").readlink()) == str(
        agent_files / "env/work/skills/wskill/SKILL.md"
    )
    assert (skill / "notes.md").is_symlink()
    before = list(target.changes.entries)
    env.refresh(target)
    assert target.changes.entries == before
    env.unlink(target)
    assert not (home / ".topsoil/AGENTS.md").exists()
    assert not skill.exists()


def test_status_lines(agent_files: Path, home: Path, make_target: MakeTarget) -> None:
    target = make_target("claude")
    env.link(target, "work")
    (home / ".claude/skills/gone").symlink_to(agent_files / "env/work/skills/gone")
    lines = env.status(target)
    src = agent_files / "env/work/AGENTS.md"
    assert lines[0] == "Per-env global agent files:"
    assert "  ✓ Current env: work" in lines
    assert f"    ✓ {home}/.claude/CLAUDE.md → {src}" in lines
    assert f"    - {home}/.grok/AGENTS.md (absent) (harness not enabled)" in lines
    assert any(line.endswith("(dangling)") and "gone" in line for line in lines)


def test_skill_links_dropped_from_the_env_are_cleaned(
    agent_files: Path, home: Path, make_target: MakeTarget
) -> None:
    target = make_target("claude")
    env.link(target, "work")
    (agent_files / "env/work/skills/wskill/SKILL.md").unlink()
    (agent_files / "env/work/skills/wskill").rmdir()
    env.refresh(target)
    assert not (home / ".claude/skills/wskill").is_symlink()


def test_env_syncs_cursor_desktop_when_cursor_exists(
    agent_files: Path, home: Path, make_target: MakeTarget
) -> None:
    (home / ".cursor/rules").mkdir(parents=True)
    write(
        home / ".cursor/rules/one.mdc",
        "---\n# Rendered by the dotfiles installer from ai/rules/common/one.md\n"
        "alwaysApply: true\n---\n\n# One\n",
    )
    target = make_target("grok")
    env.link(target, "work")

    env_mdc = home / ".cursor/rules/dot-ai-env.mdc"
    assert env_mdc.read_text() == (
        "---\n"
        "# Rendered by dot ai env from agent-files/env/work/AGENTS.md; edit that file directly.\n"
        "alwaysApply: true\n"
        "---\n"
        "\n"
        "# Work env\n"
    )
    assert str((home / ".cursor/skills/wskill").readlink()) == str(
        agent_files / "env/work/skills/wskill"
    )
    assert any(".cursor/rules/dot-ai-env.mdc" in line for line in env.status(target))

    before = list(target.changes.entries)
    env.refresh(target)
    assert target.changes.entries == before

    assert env.unlink(target) >= 1
    assert not env_mdc.exists()
    assert not (home / ".cursor/skills/wskill").exists()
    assert (home / ".cursor/rules/one.mdc").exists()
