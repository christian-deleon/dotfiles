from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pytest

from dotcli.core import changes
from dotcli.engine import handlers, install, pkg, plan, release
from dotcli.engine.host import Host
from dotcli.engine.model import Item, load_profile
from tests.engine.fakes import FakeBin
from tests.fixture_repo import make_repo

ARCH = Host(facts={"linux": True, "omarchy": True, "hyprland": True}, pkg_manager="arch")


class Calls:
    def __init__(self) -> None:
        self.log: list[str] = []
        self.fail: set[str] = set()


@pytest.fixture
def calls(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Calls:
    record = Calls()

    def pkg_install(pm: str, packages: Sequence[str]) -> bool:
        record.log.append(f"{pm} {' '.join(packages)}")
        return not record.fail.intersection(packages)

    def release_install(item: Item, *, force: bool = False) -> bool:
        record.log.append(f"release {item.name}")
        return f"release:{item.name}" not in record.fail

    def run_once(name: str, *, root: Path | None = None) -> bool:
        if handlers.ran(name):
            return True
        handlers._ran.add(name)  # pyright: ignore[reportPrivateUsage]
        record.log.append(f"handler {name}")
        return name not in record.fail

    def run_script(script: Path) -> bool:
        record.log.append(f"script {script.name}")
        return f"script:{script.name}" not in record.fail

    monkeypatch.setattr(pkg, "install", pkg_install)
    monkeypatch.setattr(release, "install_item", release_install)
    monkeypatch.setattr(handlers, "run_once", run_once)
    monkeypatch.setattr(handlers, "_ran", set[str]())
    monkeypatch.setattr(install, "run_script", run_script)
    FakeBin(tmp_path, monkeypatch, alone=True)
    return record


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = make_repo(tmp_path / "dotfiles")
    for pkg_name in ("nvim", "bpkg"):
        (root / pkg_name / ".config" / pkg_name).mkdir(parents=True)
    return root


def absent(present: set[str]) -> plan.Presence:
    return lambda item: item.name in present


def run(repo: Path, names: list[str], present: set[str] | None = None, **kwargs: object) -> bool:
    return install.install_items(
        names,
        root=repo,
        host=ARCH,
        profile=kwargs.pop("profile", None),  # type: ignore[arg-type]
        present=absent(present or set()),
        **kwargs,  # type: ignore[arg-type]
    )


def test_missing_packages_install_in_one_batch(repo: Path, calls: Calls) -> None:
    assert run(repo, ["jq", "rg", "mise"], present={"mise"})
    assert calls.log == ["arch jq ripgrep"]
    assert changes.RECORDER.entries == ["installed jq", "installed ripgrep"]


def test_a_failed_batch_retries_one_by_one(repo: Path, calls: Calls) -> None:
    calls.fail.add("ripgrep")
    assert not run(repo, ["jq", "rg"])
    assert calls.log == ["arch jq ripgrep", "arch jq", "arch ripgrep"]
    assert changes.RECORDER.entries == ["installed jq"]


def test_release_then_script_fallback(repo: Path, calls: Calls) -> None:
    host = Host(facts={"linux": True}, pkg_manager="apt")
    calls.fail.add("release:fzf")
    assert install.install_items(["fzf"], root=repo, host=host, profile=None, present=absent(set()))
    assert calls.log == ["release fzf", "script install-fzf.sh"]
    assert changes.RECORDER.entries == ["installed fzf"]


def test_no_install_method_fails(
    repo: Path, calls: Calls, capsys: pytest.CaptureFixture[str]
) -> None:
    assert not run(repo, ["ghost"])
    assert "No install method for ghost" in capsys.readouterr().err


def test_unknown_and_refused_items_fail_but_the_rest_install(
    repo: Path, calls: Calls, capsys: pytest.CaptureFixture[str]
) -> None:
    desk = load_profile(repo / "profiles" / "desk.yaml")
    assert not run(repo, ["nope", "grok", "jq"], profile=desk)
    err = capsys.readouterr().err
    assert "Unknown item: nope" in err
    assert "grok is not in profiles/desk.yaml" in err
    assert calls.log == ["arch jq"]


def test_items_whose_requires_fail_are_skipped(
    repo: Path, calls: Calls, capsys: pytest.CaptureFixture[str]
) -> None:
    host = Host(facts={"linux": True}, pkg_manager="arch")
    assert install.install_items(
        ["hypr"], root=repo, host=host, profile=None, present=absent(set())
    )
    assert "Skipping hypr" in capsys.readouterr().err
    assert calls.log == []


def test_configs_then_hooks_once(repo: Path, calls: Calls) -> None:
    (repo / "scripts" / "tools" / "install-claude.sh").write_text("")
    assert run(repo, ["claude", "grok", "hypr"], present={"claude", "grok"})
    assert calls.log == [
        "handler install_ai_claude",
        "handler install_ai_grok",
        "handler install_hypr_config",
        "handler generate_mcp_configs",
    ]


def test_hooks_skip_items_whose_install_failed(repo: Path, calls: Calls) -> None:
    calls.fail.add("script:install-claude.sh")
    assert not run(repo, ["claude"])
    assert "handler generate_mcp_configs" not in calls.log
    assert "handler install_ai_claude" in calls.log


def test_a_hook_still_runs_for_another_item_that_installed(repo: Path, calls: Calls) -> None:
    calls.fail.add("script:install-claude.sh")
    assert not run(repo, ["claude", "grok"])
    assert "handler generate_mcp_configs" in calls.log


def test_tools_only_skips_configs_and_hooks(repo: Path, calls: Calls) -> None:
    assert run(repo, ["neovim", "jq"], tools_only=True)
    assert calls.log == ["arch neovim jq"]


def test_a_failed_handler_fails_its_item(repo: Path, calls: Calls) -> None:
    calls.fail.add("install_hypr_config")
    assert not run(repo, ["hypr"])


# ─── Stow configs ─────────────────────────────────────────────────────────────


def test_stow_falls_back_to_a_plain_link(repo: Path, calls: Calls) -> None:
    home = Path.home()
    assert run(repo, ["btop"])
    link = home / ".config" / "bpkg"
    assert link.is_symlink()
    assert link.resolve() == (repo / "bpkg" / ".config" / "bpkg").resolve()
    assert changes.RECORDER.entries == ["stowed bpkg"]
    assert run(repo, ["btop"])
    assert changes.RECORDER.entries == ["stowed bpkg"]


def test_stow_backs_up_a_real_directory(repo: Path, calls: Calls) -> None:
    home = Path.home()
    (home / ".config" / "bpkg").mkdir(parents=True)
    (home / ".config" / "bpkg" / "mine").write_text("keep")
    assert run(repo, ["btop"])
    assert (home / "dotfiles_backup" / ".config" / "bpkg" / "mine").read_text() == "keep"
    assert (home / ".config" / "bpkg").is_symlink()


def test_stow_single_file_package(repo: Path, calls: Calls) -> None:
    (repo / "bpkg" / ".config" / "bpkg").rmdir()
    (repo / "bpkg" / ".config" / "bpkg.toml").write_text("x")
    assert run(repo, ["btop"])
    assert (Path.home() / ".config" / "bpkg.toml").is_symlink()


def test_stow_uses_omadot_when_stow_is_here(repo: Path, calls: Calls, tmp_path: Path) -> None:
    for name in ("stow", "omadot"):
        script = tmp_path / "fakebin" / name
        script.write_text(f'#!/bin/bash\necho "{name} $*" >> {tmp_path / "stow.log"}\n')
        script.chmod(0o755)
    assert run(repo, ["btop"])
    assert (tmp_path / "stow.log").read_text() == "omadot put bpkg\n"


def test_missing_stow_package_fails(repo: Path, calls: Calls) -> None:
    (repo / "bpkg" / ".config" / "bpkg").rmdir()
    assert not run(repo, ["btop"])


# ─── Tombstones ───────────────────────────────────────────────────────────────


def test_tombstones_remove_declared_paths(repo: Path, calls: Calls) -> None:
    home = Path.home()
    (home / ".config" / "blesh").mkdir(parents=True)
    (home / ".config" / "blesh" / "x").write_text("")
    (home / ".blerc").symlink_to("/nowhere")
    install.apply_tombstones(repo, ARCH)
    assert not (home / ".config" / "blesh").exists()
    assert not (home / ".blerc").is_symlink()
    assert changes.RECORDER.entries == [
        f"removed retired {home}/.config/blesh",
        f"removed retired {home}/.blerc",
    ]
    install.apply_tombstones(repo, ARCH)
    assert len(changes.RECORDER.entries) == 2


def test_tombstones_respect_requires_and_unsafe_names(
    repo: Path, calls: Calls, capsys: pytest.CaptureFixture[str]
) -> None:
    (repo / "tombstones.yaml").write_text(
        "mac:\n  description: Mac only\n  requires: [darwin]\n  home: [.macrc]\n"
        "bad:\n  description: Unsafe\n  home: ['../escape']\n"
    )
    home = Path.home()
    (home / ".macrc").write_text("")
    (home.parent / "escape").write_text("")
    install.apply_tombstones(repo, ARCH)
    assert (home / ".macrc").exists()
    assert (home.parent / "escape").exists()
    assert "unsafe path name" in capsys.readouterr().err
