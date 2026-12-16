from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from dotcli.main import cli, run
from tests.engine.fakes import FakeBin

THEMES = "omarchy/.config/omarchy/themes"


def git(*args: str | Path, cwd: Path) -> None:
    subprocess.run(["git", *map(str, args)], cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (Path.home() / ".gitconfig").write_text(
        "[user]\n\tname = T\n\temail = t@e\n[init]\n\tdefaultBranch = main\n"
        '[protocol "file"]\n\tallow = always\n'
    )
    root = tmp_path / "dotfiles"
    root.mkdir()
    git("init", "-q", root, cwd=tmp_path)
    (root / THEMES).mkdir(parents=True)
    monkeypatch.setenv("DOTFILES_DIR", str(root))
    return root


@pytest.fixture
def theme_origin(tmp_path: Path) -> Path:
    origin = tmp_path / "omarchy-nord-theme"
    origin.mkdir()
    git("init", "-q", origin, cwd=tmp_path)
    (origin / "colors.toml").write_text("x\n")
    git("add", ".", cwd=origin)
    git("commit", "-qm", "theme", cwd=origin)
    return origin


def test_theme_add_derives_the_name(
    repo: Path, theme_origin: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(cli, ["theme", "add", str(theme_origin)]) == 0
    assert (repo / THEMES / "nord" / "colors.toml").is_file()
    assert run(cli, ["theme", "add", str(theme_origin)]) == 1
    assert "already exists" in capsys.readouterr().err


def test_theme_list_shows_urls(
    repo: Path, theme_origin: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    run(cli, ["theme", "add", str(theme_origin)])
    capsys.readouterr()
    assert run(cli, ["theme", "ls"]) == 0
    out = capsys.readouterr().out
    assert "nord" in out
    assert str(theme_origin) in out


def test_theme_update_without_themes(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert run(cli, ["theme", "update"]) == 0
    assert "No themes installed yet" in capsys.readouterr().err


def test_theme_update_pulls_initialized_themes(
    repo: Path, theme_origin: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    run(cli, ["theme", "add", str(theme_origin)])
    (theme_origin / "colors.toml").write_text("y\n")
    git("commit", "-qam", "more", cwd=theme_origin)
    assert run(cli, ["theme", "up"]) == 0
    assert (repo / THEMES / "nord" / "colors.toml").read_text() == "y\n"
    assert "Updated 1 theme(s)" in capsys.readouterr().err


def test_brew_bundle_needs_a_profile(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (repo / "brew").mkdir()
    (repo / "brew" / "Brewfile-home").write_text("")
    assert run(cli, ["brew", "bundle"]) == 1
    captured = capsys.readouterr()
    assert "Please specify a Brewfile profile." in captured.err
    assert "Brewfile-home" in captured.out


def test_brew_bundle_and_save(repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = FakeBin(tmp_path, monkeypatch)
    fake.add("brew")
    assert run(cli, ["brew", "bundle", "work"]) == 0
    assert run(cli, ["brew", "save", "home"]) == 0
    assert fake.calls() == [
        f"brew bundle --file={repo}/brew/Brewfile-work",
        f"brew bundle dump --file={repo}/brew/Brewfile-home --force",
    ]


@pytest.mark.parametrize(("installer_exit", "code"), [(0, 0), (3, 1)])
def test_brew_install_reports_the_installer_status(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, installer_exit: int, code: int
) -> None:
    fake = FakeBin(tmp_path, monkeypatch)
    fake.add("curl", f"echo 'exit {installer_exit}'")
    assert run(cli, ["brew", "install"]) == code
    assert len(fake.calls()) == 1
