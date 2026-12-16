from __future__ import annotations

from pathlib import Path

import pytest

from dotcli.engine import host, plan
from dotcli.engine.host import Host
from dotcli.engine.model import Item
from dotcli.main import cli, run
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
    monkeypatch.setenv("DOTFILES_DIR", str(root))
    monkeypatch.setattr(host, "current", lambda: OMARCHY)

    def present(item: Item) -> bool:
        return item.name == "jq"

    monkeypatch.setattr(plan, "item_present", present)
    return root


def test_profile_list_marks_compatible_and_active(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (repo / ".active-profile").write_text("desk\n")
    assert run(cli, ["self", "profile", "list"]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0] == f"  {'desk':<25} — Desktop ✓ ★"
    assert out[1] == f"  {'server':<25} — Server"
    assert "  ✓ = compatible with this host" in out
    assert "  ★ = currently active" in out


def test_profile_show_without_a_profile(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert run(cli, ["self", "profile", "show"]) == 0
    assert "No active profile" in capsys.readouterr().out


def test_profile_show(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (repo / ".active-profile").write_text("server\n")
    assert run(cli, ["self", "profile", "show"]) == 0
    out = capsys.readouterr().out
    assert "Active profile: server" in out
    assert "Compatible:     NO" in out


def test_check_passes_on_a_clean_repo(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert run(cli, ["self", "check"]) == 0


def test_check_fails_and_lists_every_error(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (repo / "profiles" / "bad.yaml").write_text("name: bad\nitems: [nope1, nope2]\n")
    assert run(cli, ["self", "check"]) == 1
    err = capsys.readouterr().err
    assert "nope1" in err
    assert "nope2" in err


def test_plan_for_items(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert run(cli, ["self", "plan", "jq", "rg", "btop"]) == 0
    out = capsys.readouterr().out
    assert "jq" in out and "installed" in out
    assert "ripgrep" in out and "arch: ripgrep" in out
    assert "stow bpkg" in out


def test_plan_with_unknown_items_exits_1(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert run(cli, ["self", "plan", "jq", "nope"]) == 1
    assert "nope" in capsys.readouterr().out


def test_plan_for_a_profile(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert run(cli, ["self", "plan", "--profile", "desk"]) == 0
    out = capsys.readouterr().out
    for name in ("jq", "ripgrep", "neovim", "hypr", "claude"):
        assert name in out
    assert "install_neovim_extras" in out


def test_plan_refuses_an_incompatible_profile(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(cli, ["self", "plan", "--profile", "server"]) == 1
    assert "requirements not met" in capsys.readouterr().err


def test_plan_defaults_to_the_active_profile(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (repo / ".active-profile").write_text("desk\n")
    assert run(cli, ["self", "plan"]) == 0
    assert "install_neovim_extras" in capsys.readouterr().out


def test_plan_without_items_or_profile_is_a_usage_error(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(cli, ["self", "plan"]) == 64


def test_plan_takes_items_or_a_profile_not_both(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(cli, ["self", "plan", "--profile", "desk", "jq"]) == 64


def test_plan_refuses_a_harness_the_active_profile_leaves_out(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (repo / ".active-profile").write_text("desk\n")
    assert run(cli, ["self", "plan", "grok"]) == 1
    assert "not in profiles/desk.yaml" in capsys.readouterr().out
