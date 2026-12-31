"""A project's own harness: stored in its private home, read by launches."""

from __future__ import annotations

from pathlib import Path

import pytest

from dotcli.ai import tool
from dotcli.core.errors import USAGE, DotError
from dotcli.main import cli, run
from dotcli.projects import harness as project_harness
from dotcli.projects.project import Project
from tests.git_fixtures import make_clone, write_gitconfig
from tests.projects.conftest import log

BLOCK = 'export AI_TOOL="cca"\nexport AI_TOOL_RESUME="cca -c"\n'


@pytest.fixture
def clone(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    write_gitconfig(Path.home())
    path = make_clone(tmp_path, "solo")
    monkeypatch.chdir(path)
    return path


def test_read_is_none_without_a_file(clone: Path, agent_files: Path) -> None:
    assert project_harness.read(Project.detect()) is None
    (agent_files / "projects/solo").mkdir(parents=True)
    assert project_harness.read(Project.detect()) is None


def test_read_returns_the_stored_name(clone: Path, agent_files: Path) -> None:
    home = agent_files / "projects/solo"
    home.mkdir(parents=True)
    (home / "harness").write_text("topsoil\n")
    assert project_harness.read(Project.detect()) == "topsoil"


def test_read_ignores_an_unknown_name(clone: Path, agent_files: Path) -> None:
    home = agent_files / "projects/solo"
    home.mkdir(parents=True)
    (home / "harness").write_text("codex\n")
    assert project_harness.read(Project.detect()) is None


def test_set_writes_the_home_and_commits(clone: Path, agent_files: Path) -> None:
    project_harness.set_(Project.detect(), "toa")
    assert (agent_files / "projects/solo/harness").read_text() == "topsoil\n"
    assert log(agent_files)[0] == "chore(solo): set harness to topsoil"


def test_set_the_same_harness_changes_nothing(clone: Path, agent_files: Path) -> None:
    project_harness.set_(Project.detect(), "topsoil")
    before = log(agent_files)
    project_harness.set_(Project.detect(), "toa")
    assert log(agent_files) == before


def test_clear_removes_the_file(clone: Path, agent_files: Path) -> None:
    project_harness.set_(Project.detect(), "grok")
    project_harness.clear(Project.detect())
    assert not (agent_files / "projects/solo/harness").exists()
    assert log(agent_files)[0] == "chore(solo): clear harness"


def test_unknown_name_is_a_usage_error(clone: Path, agent_files: Path) -> None:
    with pytest.raises(DotError, match=r"Unknown AI tool: codex") as err:
        project_harness.set_(Project.detect(), "codex")
    assert err.value.code == USAGE


def test_a_harness_the_profile_leaves_out_is_refused(
    clone: Path, agent_files: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "dotfiles"
    (root / "profiles").mkdir(parents=True)
    (root / "profiles/custom.yaml").write_text("name: custom\nitems: [claude, grok]\n")
    monkeypatch.setenv("DOTFILES_DIR", str(root))
    monkeypatch.setenv("DOTFILES_PROFILE", "custom")
    with pytest.raises(DotError, match=r"topsoil is not in profiles/custom\.yaml"):
        project_harness.set_(Project.detect(), "topsoil")


def test_command_shows_sets_and_clears(
    clone: Path, agent_files: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(cli, ["project", "harness"]) == 0
    assert capsys.readouterr().out == "none\n"
    assert run(cli, ["project", "harness", "toa"]) == 0
    assert (agent_files / "projects/solo/harness").read_text() == "topsoil\n"
    capsys.readouterr()
    assert run(cli, ["project", "harness"]) == 0
    assert capsys.readouterr().out == "topsoil\n"
    assert run(cli, ["project", "harness", "--clear"]) == 0
    capsys.readouterr()
    assert run(cli, ["project", "harness"]) == 0
    assert capsys.readouterr().out == "none\n"


def test_command_refuses_clear_with_a_name(clone: Path, agent_files: Path) -> None:
    assert run(cli, ["project", "harness", "--clear", "grok"]) == 64


def test_current_for_uses_the_project_harness(
    clone: Path, agent_files: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (Path.home() / ".localrc").write_text(BLOCK)
    assert tool.current_for() == ("cca", "cca -c")
    home = agent_files / "projects/solo"
    home.mkdir(parents=True)
    (home / "harness").write_text("topsoil\n")
    assert tool.current_for() == ("toa", "toa -c")


def test_current_for_falls_back_when_the_profile_leaves_it_out(
    clone: Path,
    agent_files: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    (Path.home() / ".localrc").write_text(BLOCK)
    home = agent_files / "projects/solo"
    home.mkdir(parents=True)
    (home / "harness").write_text("topsoil\n")
    root = tmp_path / "dotfiles"
    (root / "profiles").mkdir(parents=True)
    (root / "profiles/custom.yaml").write_text("name: custom\nitems: [claude, grok]\n")
    monkeypatch.setenv("DOTFILES_DIR", str(root))
    monkeypatch.setenv("DOTFILES_PROFILE", "custom")
    assert tool.current_for() == ("cca", "cca -c")
    assert "topsoil is this project's harness" in capsys.readouterr().err


def test_current_for_outside_a_repository(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (Path.home() / ".localrc").write_text(BLOCK)
    monkeypatch.chdir(tmp_path)
    assert tool.current_for() == ("cca", "cca -c")
