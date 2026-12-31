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
        ("to", "topsoil"),
        ("toa", "topsoil"),
        ("topsoil", "topsoil"),
        ("codex", None),
        ("", None),
    ],
)
def test_normalize(name: str, expected: str | None) -> None:
    assert harness.normalize(name) == expected


def test_labels_and_cli() -> None:
    assert harness.label("claude") == "Claude Code — cca, resume: cca -c"
    assert harness.label("antigravity") == "Antigravity — aga, resume: aga -c"
    assert harness.label("topsoil") == "Topsoil — toa, resume: toa -c"
    assert harness.cli("opencode") == ("oca", "oca -c")
    assert harness.cli("topsoil") == ("toa", "toa -c")


def test_paths(tmp_path: Path) -> None:
    assert harness.config_dir("claude", tmp_path) == tmp_path / ".claude"
    assert harness.config_dir("opencode", tmp_path) == tmp_path / ".config/opencode"
    assert harness.skills_dir("antigravity", tmp_path) == tmp_path / ".gemini/config/skills"
    assert harness.instructions("claude", tmp_path) == tmp_path / ".claude/CLAUDE.md"
    assert harness.instructions("grok", tmp_path) == tmp_path / ".grok/AGENTS.md"
    assert harness.config_dir("topsoil", tmp_path) == tmp_path / ".topsoil"
    assert harness.skills_dir("topsoil", tmp_path) == tmp_path / ".topsoil/skills"
    assert harness.instructions("topsoil", tmp_path) == tmp_path / ".topsoil/AGENTS.md"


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
    topsoil = home / ".local/bin/topsoil"
    topsoil.write_text("#!/bin/sh\n")
    topsoil.chmod(0o755)
    assert harness.enabled_list(None, home) == (
        "grok",
        "opencode",
        "antigravity",
        "topsoil",
    )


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
        ("topsoil", "topsoil"),
        ("/home/me/.local/bin/topsoil", "topsoil"),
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
    [
        ("claude", "claude"),
        ("agy", "agy"),
        ("antigravity", "agy"),
        ("oca", "opencode"),
        ("toa", "topsoil"),
        ("topsoil", "topsoil"),
    ],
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
        ("topsoil --permission-mode bypass", True),
        ("topsoil --permission-mode=bypass", True),
        ("topsoil --yes", True),
        ("topsoil -y", False),
        ("topsoil", False),
        ("topsoil --permission-mode default", False),
    ],
)
def test_auto_approve_reads_the_command_line(args: str, expected: bool) -> None:
    assert harness.auto_approve(args) is expected


@pytest.mark.parametrize(
    ("tool", "expected"),
    [
        ("cl", "claude"),
        ("cca -c", "claude --permission-mode bypassPermissions -c"),
        ("gr", "grok --trust"),
        ("gra -r x", "grok --always-approve --trust -r x"),
        ("oca", "opencode --auto"),
        ("aga", "agy --dangerously-skip-permissions"),
        ("to", "topsoil"),
        ("toa -c", "topsoil --permission-mode bypass -c"),
        ("claude --x", "claude --x"),
        ("vim .", "vim ."),
    ],
)
def test_expand_spells_out_the_shortcuts(tool: str, expected: str) -> None:
    assert harness.expand(tool) == expected


@pytest.mark.parametrize(
    ("tool", "expected"),
    [
        ("claude --x", "cca --x"),
        ("cl", "cca"),
        ("oc", "oca"),
        ("opencode -s x", "oca -s x"),
        ("gr -c", "gra -c"),
        ("agy", "aga"),
        ("to", "toa"),
        ("topsoil -c", "toa -c"),
        ("cca", "cca"),
        ("/usr/bin/claude", "/usr/bin/claude"),
        ("vim", "vim"),
    ],
)
def test_auto_swaps_in_the_auto_approve_alias(tool: str, expected: str) -> None:
    assert harness.auto(tool) == expected


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("gra -c", "grok"),
        ("/usr/lib/node_modules/bin/opencode.exe -s x", "opencode"),
        ("claude --model opus", "claude"),
        ("agy", "antigravity"),
        ("toa -c", "topsoil"),
        ("topsoil --model x", "topsoil"),
        ("claude.exe", None),
        ("vim", None),
    ],
)
def test_of_command_names_the_harness(command: str, expected: str | None) -> None:
    assert harness.of_command(command) == expected


@pytest.mark.parametrize(
    ("binary", "command", "expected"),
    [
        ("claude", "claude", ["--model", "opus", "--effort", "high"]),
        ("agy", "agy", ["--model", "opus", "--effort", "high"]),
        ("claude", "claude --model x", ["--effort", "high"]),
        ("grok", "grok --trust", ["-m", "opus", "--reasoning-effort", "high"]),
        ("grok", "grok -m x --effort y", []),
        ("opencode", "opencode", []),
        ("topsoil", "topsoil", ["--model", "opus", "--effort", "high"]),
        ("topsoil", "topsoil --model x", ["--effort", "high"]),
        ("topsoil", "topsoil -m x --effort y", []),
    ],
)
def test_model_args_per_harness(binary: str, command: str, expected: list[str]) -> None:
    assert harness.model_args(binary, "opus", "high", command.split()) == expected


def test_model_args_skip_what_is_unset() -> None:
    assert harness.model_args("claude", None, "low", ["claude"]) == ["--effort", "low"]
    assert harness.model_args("grok", "g", None, ["grok"]) == ["-m", "g"]


@pytest.mark.parametrize(
    ("binary", "expected"),
    [
        ("opencode", '--prompt="$P"'),
        ("agy", '-i "$P"'),
        ("claude", '"$P"'),
        ("grok", '"$P"'),
    ],
)
def test_prompt_arg_per_harness(binary: str, expected: str) -> None:
    assert harness.prompt_arg(binary, "P") == expected


def test_resume_args() -> None:
    assert harness.resume_args("grok", "abc") == ["-r", "abc"]
    assert harness.resume_args("opencode", "ses_1") == ["-s", "ses_1"]
    assert harness.resume_args("claude", "x") is None


@pytest.mark.parametrize(
    ("model", "name", "expected"),
    [
        ("opus", "claude", True),
        ("sonnet", "grok", False),
        ("grok-4", "grok", True),
        ("grok-4", "claude", False),
        ("gpt-5", "claude", True),
    ],
)
def test_model_fits_a_harness_without_a_saved_one(model: str, name: str, expected: bool) -> None:
    assert harness.model_fits(model, name) is expected
