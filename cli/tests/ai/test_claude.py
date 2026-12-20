from __future__ import annotations

import json
import stat
from pathlib import Path

import pytest

from dotcli.ai import claude
from tests.ai.conftest import MakeTarget, write


def hook(root: Path, script: str) -> dict[str, str]:
    return {"type": "command", "command": f"{root}/ai/hooks/{script}"}


def wanted(root: Path) -> dict[str, list[dict[str, object]]]:
    return {
        "SessionStart": [
            {
                "hooks": [
                    hook(root, "session_state.sh idle"),
                    hook(root, "session_start_layout.sh"),
                ]
            }
        ],
        "UserPromptSubmit": [
            {
                "hooks": [
                    hook(root, "user_prompt_submit_clear.sh"),
                    hook(root, "session_state.sh working"),
                ]
            }
        ],
        "PreToolUse": [
            {"hooks": [hook(root, "session_state.sh blocked")], "matcher": "AskUserQuestion"},
            {"hooks": [hook(root, "pre_tool_use_boundaries.sh")]},
        ],
        "PostToolUse": [{"hooks": [hook(root, "session_state.sh working")]}],
        "Stop": [
            {
                "hooks": [
                    hook(root, "stop_notify.sh"),
                    hook(root, "session_state.sh idle"),
                    hook(root, "issue_close_gate.sh"),
                ]
            }
        ],
        "StopFailure": [{"hooks": [hook(root, "session_state.sh idle")]}],
        "Notification": [
            {
                "hooks": [
                    hook(root, "notification_notify.sh"),
                    hook(root, "session_state.sh blocked"),
                ],
                "matcher": "permission_prompt|elicitation_dialog",
            }
        ],
        "SessionEnd": [{"hooks": [hook(root, "session_state.sh exited")]}],
    }


ATTRIBUTION = {"commit": "", "pr": "", "sessionUrl": False}
DENY = ["Read(~/.ssh/**)", "Read(~/.aws/**)", "Read(~/.config/op/**)"]


def test_install_links_and_writes_settings(root: Path, home: Path, make_target: MakeTarget) -> None:
    target = make_target("claude")
    claude.install(target)
    assert sorted(p.name for p in (home / ".claude/skills").iterdir()) == ["alpha", "beta"]
    assert (home / ".claude/agents/planner.md").is_file()
    assert sorted(p.name for p in (home / ".claude/rules").iterdir()) == ["one.md", "two.md"]
    settings = home / ".claude/settings.json"
    text = settings.read_text()
    assert json.loads(text) == {
        "hooks": wanted(root),
        "attribution": ATTRIBUTION,
        "permissions": {"deny": DENY},
    }
    assert text.startswith('{\n  "hooks": {\n    "SessionStart": [\n')
    assert stat.S_IMODE(settings.stat().st_mode) == 0o600
    assert "updated Claude hooks in ~/.claude/settings.json" in target.changes.entries

    before = list(target.changes.entries)
    claude.install(target)
    assert target.changes.entries == before


def test_settings_keep_foreign_hooks_and_drop_retired_ones(
    root: Path, home: Path, make_target: MakeTarget
) -> None:
    foreign = {"type": "command", "command": "/usr/bin/other"}
    write(
        home / ".claude/settings.json",
        json.dumps(
            {
                "model": "opus",
                "hooks": {
                    "Stop": [
                        {"hooks": [hook(root, "retired.sh"), foreign]},
                        {"hooks": [hook(root, "stop_notify.sh")]},
                    ],
                    "Old": [{"hooks": [hook(root, "gone.sh")]}],
                },
                "attribution": {"commit": "x", "extra": 1},
                "permissions": {"deny": ["Read(/.env)"], "allow": ["Bash(npm test)"]},
            }
        ),
    )
    target = make_target("claude")
    claude.ensure_settings(target)
    data = json.loads((home / ".claude/settings.json").read_text())
    assert list(data) == ["model", "hooks", "attribution", "permissions"]
    assert data["permissions"]["deny"] == ["Read(/.env)", *DENY]
    assert data["permissions"]["allow"] == ["Bash(npm test)"]
    assert data["attribution"] == {"commit": "", "extra": 1, "pr": "", "sessionUrl": False}
    assert "Old" not in data["hooks"]
    assert data["hooks"]["Stop"] == [{"hooks": [foreign]}, *wanted(root)["Stop"]]
    assert list(data["hooks"]) == ["Stop", *[e for e in wanted(root) if e != "Stop"]]


def test_unparseable_settings_are_left_alone(
    home: Path, make_target: MakeTarget, capsys: pytest.CaptureFixture[str]
) -> None:
    write(home / ".claude/settings.json", "[1, 2]")
    target = make_target("claude")
    claude.ensure_settings(target)
    assert (home / ".claude/settings.json").read_text() == "[1, 2]"
    assert "leaving Claude settings unchanged" in capsys.readouterr().err
    assert target.changes.entries == []
