from __future__ import annotations

from pathlib import Path

import pytest

from dotcli.core.errors import DotError
from dotcli.engine import profiles
from dotcli.engine.host import Host
from tests.fixture_repo import make_repo

OMARCHY = Host(facts={"linux": True, "omarchy": True}, pkg_manager="arch")


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("DOTFILES_PROFILE", raising=False)
    monkeypatch.delenv("DOTFILES_PROFILE_FROM_STATE", raising=False)
    root = make_repo(tmp_path / "dotfiles")
    (root / "profiles" / ".hidden.yaml").write_text("name: hidden\n")
    return root


def test_list_skips_underscore_and_dot_files_and_sorts(repo: Path) -> None:
    assert profiles.names(repo) == ["desk", "server"]


def test_list_without_a_profiles_dir(tmp_path: Path) -> None:
    assert profiles.names(tmp_path) == []


def test_load_missing_profile(repo: Path) -> None:
    with pytest.raises(DotError, match="Profile not found: nope"):
        profiles.load(repo, "nope")


def test_compatible(repo: Path) -> None:
    assert profiles.compatible(profiles.load(repo, "desk"), OMARCHY)
    assert not profiles.compatible(profiles.load(repo, "server"), OMARCHY)


def test_no_active_profile(repo: Path) -> None:
    assert profiles.active_name(repo) is None
    assert profiles.active(repo) is None


def test_state_file_names_the_active_profile(repo: Path) -> None:
    (repo / ".active-profile").write_text("desk\n")
    assert profiles.active_name(repo) == "desk"
    active = profiles.active(repo)
    assert active is not None and active.name == "desk"


def test_state_file_newlines_are_removed(repo: Path) -> None:
    (repo / ".active-profile").write_text("de\nsk\n\n")
    assert profiles.active_name(repo) == "desk"


def test_env_wins_over_the_state_file(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (repo / ".active-profile").write_text("desk\n")
    monkeypatch.setenv("DOTFILES_PROFILE", "server")
    assert profiles.active_name(repo) == "server"


def test_env_copied_from_state_defers_to_the_file(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (repo / ".active-profile").write_text("desk\n")
    monkeypatch.setenv("DOTFILES_PROFILE", "server")
    monkeypatch.setenv("DOTFILES_PROFILE_FROM_STATE", "1")
    assert profiles.active_name(repo) == "desk"
    (repo / ".active-profile").unlink()
    assert profiles.active_name(repo) is None


def test_empty_env_falls_through_to_the_file(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (repo / ".active-profile").write_text("desk\n")
    monkeypatch.setenv("DOTFILES_PROFILE", "")
    assert profiles.active_name(repo) == "desk"


def test_active_profile_whose_file_is_gone_is_none(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DOTFILES_PROFILE", "retired")
    assert profiles.active_name(repo) == "retired"
    assert profiles.active(repo) is None


def test_for_install_checks_existence_pin_and_compatibility(repo: Path) -> None:
    assert profiles.for_install(repo, "desk", OMARCHY).name == "desk"
    with pytest.raises(DotError, match="Profile not found: nope"):
        profiles.for_install(repo, "nope", OMARCHY)
    with pytest.raises(DotError, match="requirements not met"):
        profiles.for_install(repo, "server", OMARCHY)
    (Path.home() / ".localrc").write_text("export DOTFILES_PROFILE=server\n")
    with pytest.raises(DotError, match=r"DOTFILES_PROFILE=server is pinned in ~/.localrc"):
        profiles.for_install(repo, "desk", OMARCHY)


def test_core_extras_table() -> None:
    assert [extra.name for extra in profiles.CORE_EXTRAS] == [
        "git-submodules",
        "git-config",
        "ssh-config",
        "ai-tool",
        "omarchy-themes",
        "default-terminal",
    ]


def fresh() -> Host:
    return Host(facts={"linux": True, "omarchy": True}, pkg_manager="arch")


def test_unmet_names_the_predicates_the_host_lacks(repo: Path) -> None:
    assert profiles.unmet(profiles.load(repo, "desk"), fresh()) == []
    assert profiles.unmet(profiles.load(repo, "server"), fresh()) == ["amazonlinux"]


def test_for_install_refuses_an_undetected_profile_unless_forced(repo: Path) -> None:
    with pytest.raises(DotError, match="requirements not met"):
        profiles.for_install(repo, "server", fresh())
    here = fresh()
    assert profiles.for_install(repo, "server", here, force=True).name == "server"
    assert here.assumed == frozenset({"amazonlinux"})


def test_forcing_a_detected_profile_overrides_nothing(repo: Path) -> None:
    here = fresh()
    profiles.for_install(repo, "desk", here, force=True)
    assert here.assumed == frozenset()


def test_the_override_is_kept_for_the_profile_it_was_made_for(repo: Path) -> None:
    server = profiles.load(repo, "server")
    (repo / ".active-profile").write_text("server\n")
    assert not profiles.active_compatible(repo, server, fresh())
    profiles.set_override(repo, "server")
    here = fresh()
    assert profiles.active_compatible(repo, server, here)
    assert here.assumed == frozenset({"amazonlinux"})


def test_a_stale_override_does_not_apply_to_another_profile(repo: Path) -> None:
    profiles.set_override(repo, "server")
    (repo / ".active-profile").write_text("desk\n")
    assert not profiles.active_compatible(repo, profiles.load(repo, "server"), fresh())


def test_clearing_the_override(repo: Path) -> None:
    profiles.set_override(repo, "server")
    profiles.set_override(repo, None)
    profiles.set_override(repo, None)
    assert not profiles.override_file(repo).exists()
