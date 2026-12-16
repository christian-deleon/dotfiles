"""What a worktree window launches: saved settings, job settings, the command line."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from dotcli.ai import history
from dotcli.core.errors import DotError
from dotcli.wt import launch
from dotcli.wt.launch import Launch
from tests.git_fixtures import git, make_bare_project


@pytest.fixture
def root(tmp_path: Path) -> Path:
    return make_bare_project(tmp_path)


def test_save_keeps_unset_values_and_drops_them_with_another_harness(root: Path) -> None:
    wt = root / "amber"
    file = root / ".git/worktrees/amber/ai-launch"
    launch.save(wt, "claude", "opus", None)
    assert file.read_text() == "harness=claude\nmodel=opus\neffort=\n"
    launch.save(wt, "claude", None, "high")
    assert launch.read(wt) == Launch("claude", "opus", "high")
    launch.save(wt, "grok", None, None)
    assert file.read_text() == "harness=grok\nmodel=\neffort=\n"
    launch.save(wt, None, "grok-4", None)
    assert launch.read(wt) == Launch("grok", "grok-4", None)


def test_a_window_kept_out_of_the_sandbox_stays_out(root: Path) -> None:
    wt = root / "amber"
    file = root / ".git/worktrees/amber/ai-launch"
    launch.save(wt, "claude", sandbox=False)
    assert file.read_text() == "harness=claude\nmodel=\neffort=\nsandbox=off\n"
    launch.save(wt, "grok", "grok-4", None)
    assert launch.read(wt) == Launch("grok", "grok-4", None, sandbox=False)
    launch.save(wt, None, sandbox=True)
    assert file.read_text() == "harness=grok\nmodel=grok-4\neffort=\n"
    assert launch.read(wt) == Launch("grok", "grok-4", None)


def test_save_without_a_git_dir(tmp_path: Path) -> None:
    with pytest.raises(DotError, match="could not save launch settings"):
        launch.save(tmp_path, "claude")


def write_table(table: object) -> None:
    state = Path.home() / ".local/state/dotfiles"
    state.mkdir(parents=True)
    (state / "ai-models.json").write_text(json.dumps(table))


def test_job_settings_come_from_the_merged_table() -> None:
    with pytest.raises(DotError, match=r"no job table at .*ai-models.json; run dot self update"):
        launch.job("review", "claude")
    write_table(
        {
            "review": {
                "claude": {"model": "opus", "effort": "high"},
                "antigravity": {"model": "pro", "cli_model": "gemini-3", "effort": "low"},
                "grok": {"model": "grok-4"},
            },
            "fast": {},
        }
    )
    assert launch.job("review", "claude") == ("opus", "high")
    assert launch.job("review", "antigravity") == ("gemini-3", "low")
    assert launch.job("review", "grok") == ("grok-4", None)
    assert launch.job("review", "opencode") == (None, None)
    with pytest.raises(DotError, match=r"unknown job 'x' \(jobs: fast, review\)"):
        launch.job("x", "claude")


def test_build_a_claude_launch(root: Path) -> None:
    wt = root / "amber"
    assert launch.build("cca", wt, prompt=False) == (
        "claude --permission-mode bypassPermissions --name proj/feat"
    )
    launch.save(wt, "claude", "opus[1m]", "high")
    assert launch.build("claude -n x", wt, prompt=True) == (
        "claude --permission-mode bypassPermissions -n x --model 'opus[1m]' --effort high "
        '"$DOT_PROMPT"'
    )


def test_build_grok_and_others(root: Path) -> None:
    wt = root / "amber"
    launch.save(wt, "grok", "grok-4", "low")
    assert launch.build("gr", wt, prompt=True) == (
        'grok --always-approve --trust -m grok-4 --reasoning-effort low "$DOT_PROMPT"'
    )
    assert launch.build("grok --model y", wt, prompt=False) == (
        "grok --always-approve --trust --model y --reasoning-effort low"
    )
    assert launch.build("oc", wt, prompt=True) == 'opencode --auto --prompt="$DOT_PROMPT"'
    assert launch.build("vim", wt, prompt=False) == "vim"


def test_build_skips_settings_of_another_harness(root: Path) -> None:
    wt = root / "amber"
    launch.save(wt, "grok", "grok-4", "low")
    assert launch.build("agy", wt, prompt=True) == (
        'agy --dangerously-skip-permissions -i "$DOT_PROMPT"'
    )
    (root / ".git/worktrees/amber/ai-launch").write_text("model=sonnet\neffort=low\n")
    assert launch.build("grok", wt, prompt=False) == "grok --always-approve --trust"
    assert launch.build("cl", wt, prompt=False).endswith("--model sonnet --effort low")


def test_build_outside_a_repository(tmp_path: Path) -> None:
    assert launch.build("cl", tmp_path, prompt=False) == (
        "claude --permission-mode bypassPermissions"
    )


def test_window_tool_resumes_with_the_saved_harness(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    wt = root / "amber"
    assert launch.window_tool(wt, "cl", "cl -c") == "cca"
    history.claude_project_dir(wt).mkdir(parents=True)
    (history.claude_project_dir(wt) / "x.jsonl").write_text("{}\n")
    assert launch.window_tool(wt, "cl", "cl -c") == "cca -c"
    launch.save(wt, "grok")
    assert launch.window_tool(wt, "cl", "cl -c") == "gra"

    def grok_session(path: Path) -> str | None:
        return "s1" if path == wt else None

    def opencode_session(path: Path) -> str:
        return "ses_9"

    monkeypatch.setattr(history, "grok_resume_id", grok_session)
    assert launch.window_tool(wt, "cl", "cl -c") == "gra -r s1"
    launch.save(wt, "opencode")
    monkeypatch.setattr(history, "opencode_resume_id", opencode_session)
    assert launch.window_tool(wt, "cl", "cl -c") == "oca -s ses_9"


def test_session_name_is_project_and_label(root: Path, tmp_path: Path) -> None:
    git("worktree", "add", "-q", "--detach", root / "calm-otter", "main", cwd=root)
    assert launch.session_name(root / "amber") == "proj/feat"
    assert launch.session_name(root / "calm-otter") == "proj/calm-otter"
    assert launch.session_name(tmp_path) is None
