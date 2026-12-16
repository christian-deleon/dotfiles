from __future__ import annotations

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
    assert (g / "config.toml").is_file() and (g / "trusted_folders.toml").is_file()
    before = list(target.changes.entries)
    grok.install(target)
    assert target.changes.entries == before
