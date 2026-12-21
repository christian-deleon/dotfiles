from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

import pytest

from dotcli.core import proc
from dotcli.engine import host, install, machine, plan, profiles, release
from dotcli.engine.host import Host
from dotcli.engine.model import Item, Profile
from dotcli.main import cli, run
from tests.fixture_repo import make_repo


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("DOTFILES_PROFILE", raising=False)
    monkeypatch.delenv("DOTFILES_PROFILE_FROM_STATE", raising=False)
    root = make_repo(tmp_path / "dotfiles")
    monkeypatch.setenv("DOTFILES_DIR", str(root))
    here = Host(facts={"linux": True, "omarchy": True}, pkg_manager="arch")
    monkeypatch.setattr(host, "current", lambda: here)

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


def test_lumos_status_is_on_by_default(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (repo / ".active-profile").write_text("desk\n")
    assert run(cli, ["self", "lumos"]) == 0
    assert capsys.readouterr().out.strip() == "Lumos: on (profile desk)"


def test_lumos_disable_then_new_status_is_off(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (repo / ".active-profile").write_text("desk\n")
    assert run(cli, ["self", "lumos", "disable"]) == 0
    assert (repo / ".lumos-disabled").read_text() == "desk\n"
    capsys.readouterr()
    assert run(cli, ["self", "lumos"]) == 0
    assert capsys.readouterr().out.strip() == "Lumos: off (profile desk)"


def test_lumos_enable_turns_it_back_on(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (repo / ".active-profile").write_text("desk\n")
    (repo / ".lumos-disabled").write_text("desk\n")
    assert run(cli, ["self", "lumos", "enable"]) == 0
    assert not (repo / ".lumos-disabled").exists()
    capsys.readouterr()
    assert run(cli, ["self", "lumos"]) == 0
    assert capsys.readouterr().out.strip() == "Lumos: on (profile desk)"


def test_lumos_disable_without_a_profile_fails(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(cli, ["self", "lumos", "disable"]) == 1
    assert "No active profile" in capsys.readouterr().err


def test_check_passes_on_a_clean_repo(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert run(cli, ["self", "check"]) == 0


def test_check_fails_and_lists_every_error(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    (repo / "profiles" / "bad.yaml").write_text("name: bad\nitems: [nope1, nope2]\n")
    assert run(cli, ["self", "check"]) == 1
    err = capsys.readouterr().err
    assert "nope1" in err
    assert "nope2" in err


def test_dry_run_for_items(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert run(cli, ["self", "install", "--dry-run", "jq", "rg", "btop"]) == 0
    out = capsys.readouterr().out
    assert "jq" in out and "installed" in out
    assert "ripgrep" in out and "arch: ripgrep" in out
    assert "stow bpkg" in out


def test_dry_run_with_unknown_items_exits_1(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert run(cli, ["self", "install", "--dry-run", "jq", "nope"]) == 1
    assert "nope" in capsys.readouterr().out


def test_dry_run_for_a_profile(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert run(cli, ["self", "install", "--dry-run", "--profile", "desk"]) == 0
    out = capsys.readouterr().out
    for name in ("jq", "ripgrep", "neovim", "hypr", "claude"):
        assert name in out
    assert "install_neovim_extras" in out


def test_dry_run_can_force_an_undetected_profile(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(cli, ["self", "install", "--dry-run", "--force", "--profile", "server"]) == 0
    assert "profile server" in capsys.readouterr().out


def test_dry_run_refuses_an_incompatible_profile(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(cli, ["self", "install", "--dry-run", "--profile", "server"]) == 1
    assert "requirements not met" in capsys.readouterr().err


def test_dry_run_defaults_to_the_active_profile(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (repo / ".active-profile").write_text("desk\n")
    assert run(cli, ["self", "install", "--dry-run"]) == 0
    assert "install_neovim_extras" in capsys.readouterr().out


def test_dry_run_without_items_or_profile_is_a_usage_error(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(cli, ["self", "install", "--dry-run"]) == 64


def test_dry_run_takes_items_or_a_profile_not_both(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(cli, ["self", "install", "--dry-run", "--profile", "desk", "jq"]) == 64


def test_dry_run_refuses_a_harness_the_active_profile_leaves_out(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (repo / ".active-profile").write_text("desk\n")
    assert run(cli, ["self", "install", "--dry-run", "grok"]) == 1
    assert "not in profiles/desk.yaml" in capsys.readouterr().out


def test_dry_run_installs_nothing(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(install, "install_items", fail_if_called)
    assert run(cli, ["self", "install", "--dry-run", "jq"]) == 0


def fail_if_called(*args: object, **kwargs: object) -> bool:
    raise AssertionError("installed during a dry run")


# ─── install / profile use / update ──────────────────────────────────────────


@pytest.fixture
def calls(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    log: list[str] = []

    def items(names: Iterable[str], **kwargs: object) -> bool:
        profile = kwargs.get("profile")
        name = profile.name if isinstance(profile, Profile) else None
        log.append(f"items {' '.join(names)} profile={name} tools_only={kwargs.get('tools_only')}")
        return "broken" not in names

    def core(root: Path, here: Host) -> None:
        log.append("core")

    def install_profile(root: Path, name: str, here: Host, force: bool = False) -> bool:
        profiles.for_install(root, name, here, force=force)
        log.append(f"profile {name}{' forced' if force else ''}")
        return True

    monkeypatch.setattr(install, "install_items", items)
    monkeypatch.setattr(machine, "core_config", core)
    monkeypatch.setattr(machine, "install_profile", install_profile)
    return log


def test_install_items_uses_the_active_profile(
    repo: Path, calls: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    (repo / ".active-profile").write_text("desk\n")
    assert run(cli, ["self", "install", "jq", "rg"]) == 0
    assert calls == ["items jq rg profile=desk tools_only=False"]
    assert "No changes" in capsys.readouterr().out


def test_install_items_exits_1_when_one_fails(repo: Path, calls: list[str]) -> None:
    assert run(cli, ["self", "install", "broken"]) == 1


def test_install_tools_only(repo: Path, calls: list[str]) -> None:
    assert run(cli, ["self", "install", "--tools-only", "jq"]) == 0
    assert calls == ["items jq profile=None tools_only=True"]


def test_tools_only_needs_items(repo: Path, calls: list[str]) -> None:
    assert run(cli, ["self", "install", "--tools-only"]) == 64


def test_install_profile_runs_core_config_first(repo: Path, calls: list[str]) -> None:
    assert run(cli, ["self", "install", "--profile", "desk"]) == 0
    assert calls == ["core", "profile desk"]


def test_install_without_a_terminal_needs_a_profile(repo: Path, calls: list[str]) -> None:
    assert run(cli, ["self", "install"]) == 64
    assert calls == []


def test_profile_use_skips_core_config(repo: Path, calls: list[str]) -> None:
    assert run(cli, ["self", "profile", "use", "desk"]) == 0
    assert calls == ["profile desk"]


def test_install_can_force_an_undetected_profile(repo: Path, calls: list[str]) -> None:
    assert run(cli, ["self", "install", "--profile", "server", "--force"]) == 0
    assert calls == ["core", "profile server forced"]


def test_force_needs_a_profile(repo: Path, calls: list[str]) -> None:
    assert run(cli, ["self", "install", "--force", "jq"]) == 64
    assert run(cli, ["self", "install", "--force"]) == 64


def test_profile_use_can_force_an_undetected_profile(repo: Path, calls: list[str]) -> None:
    assert run(cli, ["self", "profile", "use", "server", "--force"]) == 0
    assert calls == ["profile server forced"]


def test_profile_show_reports_a_kept_override(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (repo / ".active-profile").write_text("server\n")
    profiles.set_override(repo, "server")
    assert run(cli, ["self", "profile", "show"]) == 0
    assert "Compatible:     forced" in capsys.readouterr().out


def test_profile_use_refuses_an_incompatible_profile(
    repo: Path, calls: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(cli, ["self", "profile", "use", "server"]) == 1
    assert "requirements not met" in capsys.readouterr().err


def test_update_dry_run_plans_and_changes_nothing(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (repo / ".active-profile").write_text("desk\n")
    monkeypatch.setattr(install, "install_items", fail_if_called)
    retired = Path.home() / ".config" / "blesh"
    retired.mkdir(parents=True)
    assert run(cli, ["self", "update", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert "Plan for profile desk" in out
    assert f"Would remove {retired}" in out
    assert retired.is_dir()


# ─── doctor / completion ──────────────────────────────────────────────────────


def test_doctor_reports_without_changing_anything(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    real_which = proc.which

    def which(name: str) -> str | None:
        return None if name in {"op", "sbx"} else real_which(name)

    monkeypatch.setattr(proc, "which", which)
    bins = Path.home() / ".local" / "bin"
    bins.mkdir(parents=True)
    (bins / "wto").symlink_to(repo / "bin" / "wto")
    (repo / ".active-profile").write_text("desk\n")
    code = run(cli, ["self", "doctor"])
    out = capsys.readouterr().out
    assert code == 1
    assert "dot link" in out and "missing" in out
    assert "stale wto link" in out
    assert "profile desk" in out and "compatible" in out
    assert (bins / "wto").is_symlink()


def test_completion_prints_the_bash_script(capsys: pytest.CaptureFixture[str]) -> None:
    assert run(cli, ["self", "completion"]) == 0
    assert "_DOT_COMPLETE" in capsys.readouterr().out


def test_release_installs_a_json_spec(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[tuple[str, str | None, bool]] = []

    def install_item(item: Item, *, force: bool = False) -> bool:
        assert item.install is not None and item.install.release is not None
        seen.append((item.name, item.install.release.repo, force))
        return item.name != "bad"

    monkeypatch.setattr(release, "install_item", install_item)
    assert run(cli, ["self", "release", "--force", "gum", '{"repo": "c/gum"}']) == 0
    assert run(cli, ["self", "release", "bad", '{"repo": "c/bad"}']) == 1
    assert seen == [("gum", "c/gum", True), ("bad", "c/bad", False)]


def complete(args: list[str], incomplete: str) -> list[str]:
    from click.shell_completion import ShellComplete

    shell = ShellComplete(cli, {}, "dot", "_DOT_COMPLETE")
    return [c.value for c in shell.get_completions(args, incomplete)]


def test_completion_offers_items_and_profiles(repo: Path) -> None:
    assert "jq" in complete(["self", "install"], "")
    assert complete(["self", "install"], "ne") == ["neovim"]
    assert complete(["self", "install", "--profile"], "") == ["desk", "server"]
    assert complete(["self", "profile", "use"], "s") == ["server"]
