from __future__ import annotations

from pathlib import Path

import pytest

from dotcli.ai import harness
from dotcli.ai.target import Target
from dotcli.core import changes
from dotcli.engine.model import Profile
from tests.fixture_repo import make_repo


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("cl", "claude"),
        ("cca", "claude"),
        ("claude", "claude"),
        ("gr", "grok"),
        ("gra", "grok"),
        ("oc", "opencode"),
        ("oca", "opencode"),
        ("ag", "antigravity"),
        ("aga", "antigravity"),
        ("agy", "antigravity"),
        ("antigravity", "antigravity"),
        ("codex", None),
        ("", None),
    ],
)
def test_normalize(name: str, expected: str | None) -> None:
    assert harness.normalize(name) == expected


def test_labels_and_cli() -> None:
    assert harness.label("claude") == "Claude Code — cca, resume: cca -c"
    assert harness.label("antigravity") == "Antigravity — aga, resume: aga -c"
    assert harness.cli("opencode") == ("oca", "oca -c")


def test_paths(tmp_path: Path) -> None:
    assert harness.config_dir("claude", tmp_path) == tmp_path / ".claude"
    assert harness.config_dir("opencode", tmp_path) == tmp_path / ".config/opencode"
    assert harness.skills_dir("antigravity", tmp_path) == tmp_path / ".gemini/config/skills"
    assert harness.instructions("claude", tmp_path) == tmp_path / ".claude/CLAUDE.md"
    assert harness.instructions("grok", tmp_path) == tmp_path / ".grok/AGENTS.md"


def test_enabled_follows_the_profile(tmp_path: Path) -> None:
    profile = Profile(name="p", items=("grok", "jq", "opencode"))
    assert harness.enabled_list(profile, tmp_path) == ("grok", "opencode")
    assert harness.allowed("grok", profile)
    assert not harness.allowed("claude", profile)
    assert harness.allowed("claude", None)


def test_without_a_profile_installed_harnesses_are_enabled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "grok").write_text("#!/bin/sh\n")
    (bin_dir / "grok").chmod(0o755)
    monkeypatch.setenv("PATH", str(bin_dir))
    home = tmp_path / "home"
    (home / ".config/opencode").mkdir(parents=True)
    (home / ".local/bin").mkdir(parents=True)
    agy = home / ".local/bin/agy"
    agy.write_text("#!/bin/sh\n")
    agy.chmod(0o755)
    assert harness.enabled_list(None, home) == ("grok", "opencode", "antigravity")


def test_host_target_reads_the_active_profile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = make_repo(tmp_path / "dotfiles")
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("DOTFILES_DIR", str(root))
    monkeypatch.setenv("DOTFILES_PROFILE", "desk")
    monkeypatch.delenv("DOTFILES_PROFILE_FROM_STATE", raising=False)
    target = Target.host()
    assert target.root == root
    assert target.home == home
    assert target.profile is not None and target.profile.name == "desk"
    assert target.harnesses == ("claude",)
    assert target.live
    assert target.changes is changes.RECORDER


def test_xdg_paths_follow_the_environment_only_for_the_live_home(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    live = Target(root=tmp_path, home=home, profile=None, harnesses=())
    other = Target(root=tmp_path, home=tmp_path / "guest", profile=None, harnesses=())
    assert live.xdg("XDG_STATE_HOME", ".local/state") == tmp_path / "state"
    assert other.xdg("XDG_STATE_HOME", ".local/state") == tmp_path / "guest/.local/state"
    assert not other.live
    assert other.tilde(tmp_path / "guest/.claude") == "~/.claude"


@pytest.mark.parametrize(
    ("comm", "expected"),
    [
        ("claude", "claude"),
        ("/usr/local/bin/grok", "grok"),
        ("opencode", "opencode"),
        ("opencode.exe", "opencode"),
        ("agy", "agy"),
        ("antigravity", None),
        ("claude-code", None),
        ("node", None),
        ("sbx", None),
    ],
)
def test_process_names_a_running_harness(comm: str, expected: str | None) -> None:
    assert harness.process(comm) == expected


@pytest.mark.parametrize(
    ("word", "expected"),
    [("claude", "claude"), ("agy", "agy"), ("antigravity", "agy"), ("oca", "opencode")],
)
def test_binary_of_a_name(word: str, expected: str) -> None:
    assert harness.binary(harness.normalize(word) or "") == expected


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        ("claude --permission-mode bypassPermissions", True),
        ("agy --dangerously-skip-permissions", True),
        ("grok --always-approve --trust", True),
        ("opencode --auto", True),
        ("opencode --auto -s x", True),
        ("opencode --autoupdate", False),
        ("x --mode auto", True),
        ("x --mode=auto", True),
        ("x --mode   auto y", True),
        ("x --mode autopilot", False),
        ("claude", False),
    ],
)
def test_auto_approve_reads_the_command_line(args: str, expected: bool) -> None:
    assert harness.auto_approve(args) is expected
