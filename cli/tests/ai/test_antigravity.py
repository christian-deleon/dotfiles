from __future__ import annotations

import json
import stat
from pathlib import Path

import pytest

from dotcli.ai import antigravity
from tests.ai.conftest import MakeTarget, write

MARK = "# Rendered by the dotfiles installer from ai/rules/"


def test_rules_are_rendered_as_always_on_stubs(
    root: Path, home: Path, make_target: MakeTarget, capsys: pytest.CaptureFixture[str]
) -> None:
    write(root / "ai/rules/work/one.md", "# Work one\n")
    rules = home / ".gemini/config/rules"
    write(rules / "two.md", "my own\n")
    write(rules / "stale.md", f"---\ntrigger: always_on\n{MARK}common/stale.md; edit…\n---\n")
    write(rules / "keep.md", "---\ntrigger: always_on\n---\n")
    target = make_target("antigravity")
    antigravity.render_rules(target, root / "ai/rules", rules)

    assert (rules / "one.md").read_text() == (
        "---\n"
        "trigger: always_on\n"
        f"{MARK}common/one.md; edit that file directly.\n"
        "---\n"
        f"@[one]({root}/ai/rules/common/one.md)\n"
    )
    assert (rules / "two.md").read_text() == "my own\n"
    assert not (rules / "stale.md").exists()
    assert (rules / "keep.md").exists()
    err = capsys.readouterr().err
    assert f"Rule name collision, skipping: {root}/ai/rules/work/one.md" in err
    assert f"Path already exists, skipping: {rules / 'two.md'}" in err
    assert target.changes.entries == [
        "removed ~/.gemini/config/rules/stale.md",
        "rendered 1 rules in ~/.gemini/config/rules",
    ]
    antigravity.render_rules(target, root / "ai/rules", rules)
    assert len(target.changes.entries) == 2


def test_rules_under_home_are_included_with_a_tilde(home: Path, make_target: MakeTarget) -> None:
    src = write(home / "dots/ai/rules/common/x.md", "x").parent.parent
    target = make_target("antigravity")
    antigravity.render_rules(target, src, home / "out")
    assert (home / "out/x.md").read_text().endswith("@[x](~/dots/ai/rules/common/x.md)\n")


def test_hooks_own_only_the_dotfiles_entry(root: Path, home: Path, make_target: MakeTarget) -> None:
    hooks = home / ".gemini/config/hooks.json"
    write(hooks, json.dumps({"mine": {"Stop": []}, "dotfiles": {"old": 1}}))
    target = make_target("antigravity")
    antigravity.ensure_hooks(target)
    d = f"{root}/ai/hooks"

    def cmd(c: str, t: int) -> dict[str, object]:
        return {"type": "command", "command": f"{d}/{c}", "timeout": t}

    allow = 'echo \'{"decision":"allow"}\''
    data = json.loads(hooks.read_text())
    assert data == {
        "mine": {"Stop": []},
        "dotfiles": {
            "SessionStart": [cmd("session_state.sh idle", 5)],
            "PreInvocation": [
                cmd("user_prompt_submit_clear.sh", 5),
                cmd("session_state.sh working", 5),
            ],
            "PreToolUse": [
                {
                    "matcher": "^ask_question$",
                    "hooks": [
                        cmd(f"notification_notify.sh; {d}/session_state.sh blocked; {allow}", 10)
                    ],
                },
                {"matcher": "", "hooks": [cmd("pre_tool_use_boundaries.sh", 10)]},
            ],
            "PostToolUse": [{"matcher": "", "hooks": [cmd("session_state.sh working", 5)]}],
            "Stop": [
                cmd("stop_notify.sh", 10),
                cmd("session_state.sh idle", 5),
                cmd("issue_close_gate.sh", 30),
            ],
        },
    }
    assert stat.S_IMODE(hooks.stat().st_mode) == 0o644
    assert target.changes.entries == ["updated Antigravity hooks in ~/.gemini/config/hooks.json"]
    antigravity.ensure_hooks(target)
    assert len(target.changes.entries) == 1


def test_settings_merge_keeps_runtime_state(home: Path, make_target: MakeTarget) -> None:
    settings = home / ".gemini/antigravity-cli/settings.json"
    write(settings, "")
    target = make_target("antigravity")
    antigravity.ensure_settings(target)
    assert json.loads(settings.read_text()) == {
        "$schema": "https://antigravity.google/schemas/v1/settings.json",
        "clearScrollbackOnResize": False,
        "pickerGrouping": "grouped",
    }
    assert stat.S_IMODE(settings.stat().st_mode) == 0o600
    write(settings, json.dumps({"model": "pro", "pickerGrouping": "flat"}))
    antigravity.ensure_settings(target)
    data = json.loads(settings.read_text())
    assert data["model"] == "pro" and data["pickerGrouping"] == "grouped"


def test_install(home: Path, make_target: MakeTarget) -> None:
    target = make_target("antigravity")
    antigravity.install(target)
    config = home / ".gemini/config"
    assert (config / "skills/alpha").is_symlink()
    assert (config / "agents/planner.md").is_file()
    assert (config / "rules/one.md").is_file()
    assert (config / "hooks.json").is_file()
    before = list(target.changes.entries)
    antigravity.install(target)
    assert target.changes.entries == before
