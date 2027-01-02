from __future__ import annotations

import json
import re
import stat
from pathlib import Path

import pytest

from dotcli.ai import grok, grok_toml
from tests.ai.conftest import MakeTarget, write
from tests.conftest import system_path

SEED = '[cli]\nauto_update = true\n\n[ui]\ntheme = "tokyonight"\n'
BASE = '[model."grok-4.7"]\ncontext_window = 500000\n'
OVERLAY = '[ui]\ntheme = "work"\n'
TRUSTED = (
    '# header\n[folders."$HOME/Projects"]\ntrusted = true\n\n[folders."~/work"]\ntrusted = true\n'
)
PROFILE = "name: custom\nitems: [grok]\n"


@pytest.fixture
def grok_src(root: Path) -> Path:
    src = root / "grok/.grok"
    write(src / "config.toml", SEED)
    write(src / "base.toml", BASE)
    write(src / "overlays/custom.toml", OVERLAY)
    write(src / "pager.toml", "pager = true\n")
    write(src / "keybindings.toml", '[agent_screen]\nmodel_picker = "Alt+M"\n')
    write(src / "trusted_folders.toml", TRUSTED)
    return src


@pytest.fixture
def fake_grok(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    script = bin_dir / "grok"
    script.write_text(
        '#!/bin/sh\n[ "$1 $2" = "completions bash" ] && echo "complete -F _grok grok"\n'
    )
    script.chmod(0o755)
    monkeypatch.setenv("PATH", system_path(bin_dir))
    return bin_dir


def test_config_is_seeded_then_merged_with_base_and_profile_overlay(
    grok_src: Path, home: Path, make_target: MakeTarget
) -> None:
    target = make_target("grok", profile_text=PROFILE)
    grok.ensure_config(target)
    config = home / ".grok/config.toml"
    expected = grok_toml.overlay_config(
        grok_toml.merge_config(grok_toml.overlay_config(grok_toml.merge_config(SEED), BASE)),
        OVERLAY,
    )
    assert config.read_text() == expected
    assert 'theme = "work"' in expected and "[compat.claude]" in expected
    assert stat.S_IMODE(config.stat().st_mode) == 0o600
    assert target.changes.entries == ["seeded ~/.grok/config.toml", "updated ~/.grok/config.toml"]
    grok.ensure_config(target)
    assert len(target.changes.entries) == 2


def test_config_through_a_symlink_writes_its_target(
    grok_src: Path, home: Path, tmp_path: Path, make_target: MakeTarget
) -> None:
    real = write(tmp_path / "real.toml", "[cli]\n")
    (home / ".grok").mkdir()
    (home / ".grok/config.toml").symlink_to(real)
    grok.ensure_config(make_target("grok"))
    assert (home / ".grok/config.toml").is_symlink()
    assert "[folder_trust]" in real.read_text()


def test_trusted_folders_are_appended_once(
    grok_src: Path, home: Path, make_target: MakeTarget
) -> None:
    dest = write(
        home / ".grok/trusted_folders.toml", f'[folders."{home}/Projects"]\ntrusted = true'
    )
    target = make_target("grok")
    grok.ensure_trusted_folders(target)
    text = dest.read_text()
    assert re.fullmatch(
        rf'\[folders\."{home}/Projects"\]\ntrusted = true\n\n'
        rf'\[folders\."{home}/work"\]\ntrusted = true\ndecided_at = \d+\n',
        text,
    )
    assert stat.S_IMODE(dest.stat().st_mode) == 0o600
    assert target.changes.entries == ["trusted 1 Grok folders"]
    grok.ensure_trusted_folders(target)
    assert dest.read_text() == text


def test_trusted_folders_start_a_new_file_without_a_blank_line(
    grok_src: Path, home: Path, make_target: MakeTarget
) -> None:
    grok.ensure_trusted_folders(make_target("grok"))
    text = (home / ".grok/trusted_folders.toml").read_text()
    assert text.startswith(f'[folders."{home}/Projects"]\ntrusted = true\ndecided_at = ')
    assert f'\n\n[folders."{home}/work"]\n' in text


def test_completion_is_cached_when_grok_is_installed(
    fake_grok: Path, home: Path, make_target: MakeTarget
) -> None:
    target = make_target("grok")
    grok.ensure_completion(target)
    dest = home / ".local/share/bash-completion/completions/grok"
    assert dest.read_text() == "complete -F _grok grok\n"
    assert stat.S_IMODE(dest.stat().st_mode) == 0o644
    grok.ensure_completion(target)
    assert target.changes.entries == ["updated grok bash completion"]


def test_no_completion_without_grok(
    home: Path, tmp_path: Path, make_target: MakeTarget, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    grok.ensure_completion(make_target("grok"))
    assert not (home / ".local/share").exists()


def test_install(
    root: Path, grok_src: Path, fake_grok: Path, home: Path, make_target: MakeTarget
) -> None:
    target = make_target("grok")
    grok.install(target)
    g = home / ".grok"
    assert sorted(p.name for p in (g / "hooks").iterdir()) == ["dotfiles.json", "session_state.sh"]
    assert (g / "skills/alpha").is_symlink()
    assert (g / "rules/one.md").is_symlink()
    assert str((g / "pager.toml").readlink()) == str(grok_src / "pager.toml")
    assert str((g / "keybindings.toml").readlink()) == str(grok_src / "keybindings.toml")
    assert (g / "config.toml").is_file() and (g / "trusted_folders.toml").is_file()
    assert not (home / ".cursor").exists()
    before = list(target.changes.entries)
    grok.install(target)
    assert target.changes.entries == before


def test_desktop_rules_render_always_apply_mdc_and_clean_stale(
    root: Path, home: Path, make_target: MakeTarget, capsys: pytest.CaptureFixture[str]
) -> None:
    write(root / "ai/rules/work/one.md", "# Work one\n")
    rules = home / ".cursor/rules"
    mark = "# Rendered by the dotfiles installer from ai/rules/"
    write(rules / "two.mdc", "my own\n")
    write(rules / "stale.mdc", f"---\n{mark}common/stale.md; edit…\nalwaysApply: true\n---\n\nx\n")
    write(
        rules / "dot-ai-env.mdc",
        "---\n# Rendered by dot ai env from agent-files/env/work/AGENTS.md\n"
        "alwaysApply: true\n---\n\n# Work\n",
    )
    target = make_target("grok")
    grok.render_desktop_rules(target, root / "ai/rules", rules)

    assert (rules / "one.mdc").read_text() == (
        "---\n"
        f"{mark}common/one.md; edit that file, then run dot self update.\n"
        "alwaysApply: true\n"
        "---\n"
        "\n"
        "# One\n"
    )
    assert (rules / "two.mdc").read_text() == "my own\n"
    assert not (rules / "stale.mdc").exists()
    assert (rules / "dot-ai-env.mdc").exists()
    err = capsys.readouterr().err
    assert f"Rule name collision, skipping: {root}/ai/rules/work/one.md" in err
    assert f"Path already exists, skipping: {rules / 'two.mdc'}" in err
    assert target.changes.entries == [
        "removed ~/.cursor/rules/stale.mdc",
        "rendered 1 rules in ~/.cursor/rules",
    ]
    grok.render_desktop_rules(target, root / "ai/rules", rules)
    assert len(target.changes.entries) == 2


def test_desktop_hooks_merge_preserves_foreign_entries(
    root: Path, home: Path, make_target: MakeTarget
) -> None:
    hooks_file = home / ".cursor/hooks.json"
    d = f"{root}/ai/hooks"
    write(
        hooks_file,
        json.dumps(
            {
                "version": 1,
                "hooks": {
                    "stop": [
                        {"type": "command", "command": f"{d}/retired.sh"},
                        {"type": "command", "command": ".cursor/hooks/mine.sh"},
                    ],
                    "afterFileEdit": [{"command": ".cursor/hooks/fmt.sh"}],
                },
            }
        ),
    )
    target = make_target("grok")
    grok.ensure_desktop_hooks(target)
    data = json.loads(hooks_file.read_text())
    assert data == {
        "version": 1,
        "hooks": {
            "afterFileEdit": [{"command": ".cursor/hooks/fmt.sh"}],
            "sessionStart": [
                {"type": "command", "command": f"{d}/session_start_layout.sh", "timeout": 15}
            ],
            "preToolUse": [
                {"type": "command", "command": f"{d}/pre_tool_use_boundaries.sh", "timeout": 10}
            ],
            "stop": [
                {"type": "command", "command": ".cursor/hooks/mine.sh"},
                {"type": "command", "command": f"{d}/stop_notify.sh", "timeout": 10},
                {
                    "type": "command",
                    "command": f"{d}/issue_close_gate.sh",
                    "timeout": 30,
                    "loop_limit": 1,
                },
            ],
        },
    }
    assert stat.S_IMODE(hooks_file.stat().st_mode) == 0o644
    assert target.changes.entries == [
        "updated Grok Build desktop app hooks in ~/.cursor/hooks.json"
    ]
    grok.ensure_desktop_hooks(target)
    assert len(target.changes.entries) == 1


def test_install_syncs_grok_desktop_when_cursor_exists(
    root: Path, grok_src: Path, fake_grok: Path, home: Path, make_target: MakeTarget
) -> None:
    (home / ".cursor").mkdir()
    target = make_target("grok")
    grok.install(target)
    cursor = home / ".cursor"
    assert (cursor / "skills/alpha").is_symlink()
    assert (cursor / "agents/planner.md").is_file()
    assert (cursor / "rules/one.mdc").is_file()
    assert (cursor / "hooks.json").is_file()
    before = list(target.changes.entries)
    grok.install(target)
    assert target.changes.entries == before
