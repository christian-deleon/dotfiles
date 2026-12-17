from __future__ import annotations

from pathlib import Path

import pytest

from dotcli.engine import pkg
from tests.engine.fakes import FakeBin


@pytest.fixture
def fake(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> FakeBin:
    monkeypatch.setattr(pkg, "_tried_stow", False)
    monkeypatch.setattr(pkg, "_apt_updated", False)
    return FakeBin(tmp_path, monkeypatch, alone=True)


def test_arch_uses_pacman_through_sudo(fake: FakeBin) -> None:
    fake.sudo()
    fake.add("pacman")
    assert pkg.install("arch", ["jq", "ripgrep"])
    assert fake.calls() == [
        "sudo pacman -S --noconfirm --needed jq ripgrep",
        "pacman -S --noconfirm --needed jq ripgrep",
    ]


def test_arch_prefers_yay(fake: FakeBin) -> None:
    fake.add("yay")
    fake.add("pacman")
    assert pkg.install("arch", ["jq"])
    assert fake.calls() == ["yay -S --noconfirm --needed jq"]


def test_dnf_installs_through_sudo(fake: FakeBin) -> None:
    fake.sudo()
    fake.add("dnf")
    assert pkg.install("dnf", ["jq"])
    assert fake.calls() == ["sudo dnf install -y jq", "dnf install -y jq"]


def test_apt_reads_the_package_lists_once_before_installing(fake: FakeBin) -> None:
    """A fresh Debian image ships without lists, so install alone finds nothing."""
    fake.sudo()
    fake.add("apt-get")
    assert pkg.install("apt", ["jq"])
    assert pkg.install("apt", ["fzf"])
    assert [c for c in fake.calls() if not c.startswith("sudo ")] == [
        "apt-get update",
        "apt-get install -y jq",
        "apt-get install -y fzf",
    ]


def test_apt_installs_even_when_a_list_fails_to_update(fake: FakeBin) -> None:
    fake.sudo()
    fake.add("apt-get", '[ "$1" = update ] && exit 100; exit 0')
    assert pkg.install("apt", ["jq"])
    assert "apt-get install -y jq" in fake.calls()


def test_brew_splits_casks(fake: FakeBin) -> None:
    fake.add("brew")
    assert pkg.install("brew", ["jq", "--cask alacritty", "fd", "--cask 1password-cli"])
    assert fake.calls() == [
        "brew install jq fd",
        "brew install --cask alacritty 1password-cli",
    ]


def test_a_failing_manager_reports_false(fake: FakeBin) -> None:
    fake.sudo()
    fake.add("apt-get", "exit 100")
    assert not pkg.install("apt", ["nope"])


def test_unknown_manager_fails(fake: FakeBin, capsys: pytest.CaptureFixture[str]) -> None:
    assert not pkg.install("unknown", ["jq"])
    assert "Unknown package manager" in capsys.readouterr().err


def test_nothing_to_install_succeeds(fake: FakeBin) -> None:
    assert pkg.install("apt", [])
    assert fake.calls() == []


def test_ensure_stow_tries_once(fake: FakeBin) -> None:
    fake.sudo()
    fake.add("apt-get", "exit 100")
    pkg.ensure_stow("apt")
    pkg.ensure_stow("apt")
    assert fake.calls().count("apt-get install -y stow") == 1


def test_ensure_stow_is_quiet_when_present(fake: FakeBin) -> None:
    fake.add("stow")
    pkg.ensure_stow("apt")
    assert fake.calls() == []
