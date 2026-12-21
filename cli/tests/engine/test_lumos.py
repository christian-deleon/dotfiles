from __future__ import annotations

from pathlib import Path

import pytest

from dotcli.core.errors import DotError
from dotcli.engine import lumos
from tests.fixture_repo import make_repo


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("DOTFILES_PROFILE", raising=False)
    monkeypatch.delenv("DOTFILES_PROFILE_FROM_STATE", raising=False)
    return make_repo(tmp_path / "dotfiles")


def test_lumos_loads_when_nothing_is_recorded(repo: Path) -> None:
    (repo / ".active-profile").write_text("desk\n")
    assert lumos.disabled(repo) is False


def test_disable_records_only_the_active_profile(repo: Path) -> None:
    (repo / ".active-profile").write_text("desk\n")
    lumos.disable(repo)
    assert lumos.disabled(repo) is True
    (repo / ".active-profile").write_text("server\n")
    assert lumos.disabled(repo) is False


def test_disable_is_idempotent(repo: Path) -> None:
    (repo / ".active-profile").write_text("desk\n")
    lumos.disable(repo)
    lumos.disable(repo)
    assert lumos.state_file(repo).read_text() == "desk\n"


def test_enable_clears_the_active_profile(repo: Path) -> None:
    (repo / ".active-profile").write_text("desk\n")
    lumos.disable(repo)
    (repo / ".active-profile").write_text("server\n")
    lumos.disable(repo)
    lumos.enable(repo)
    assert lumos.disabled(repo) is False
    (repo / ".active-profile").write_text("desk\n")
    assert lumos.disabled(repo) is True


def test_enable_is_idempotent(repo: Path) -> None:
    (repo / ".active-profile").write_text("desk\n")
    lumos.enable(repo)
    assert lumos.disabled(repo) is False
    assert not lumos.state_file(repo).exists()


def test_enable_removes_the_state_file_when_the_last_profile_is_cleared(repo: Path) -> None:
    (repo / ".active-profile").write_text("desk\n")
    lumos.disable(repo)
    lumos.enable(repo)
    assert not lumos.state_file(repo).exists()


def test_disable_without_an_active_profile_fails(repo: Path) -> None:
    with pytest.raises(DotError, match="No active profile"):
        lumos.disable(repo)


def test_enable_without_an_active_profile_fails(repo: Path) -> None:
    with pytest.raises(DotError, match="No active profile"):
        lumos.enable(repo)
