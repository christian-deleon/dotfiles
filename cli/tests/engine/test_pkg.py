from __future__ import annotations

from pathlib import Path

import pytest

from dotcli.engine import pkg
from tests.engine.fakes import FakeBin


@pytest.fixture
def fake(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> FakeBin:
    monkeypatch.setattr(pkg, "_tried_stow", False)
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


@pytest.mark.parametrize(
    ("pm", "tool", "argv"),
    [("apt", "apt-get", "apt-get install -y jq"), ("dnf", "dnf", "dnf install -y jq")],
)
def test_apt_and_dnf(fake: FakeBin, pm: str, tool: str, argv: str) -> None:
    fake.sudo()
    fake.add(tool)
    assert pkg.install(pm, ["jq"])
    assert fake.calls()[1] == argv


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
