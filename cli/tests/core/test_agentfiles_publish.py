"""A commit in the production agent-files is pushed, and the dotfiles origin/main
records it."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pytest

from dotcli.core import agentfiles, paths
from tests.git_fixtures import git, make_origin, write_gitconfig


@dataclass(frozen=True)
class Machine:
    production: Path
    files: Path
    dotfiles_origin: Path
    files_origin: Path

    def change(self, text: str = "x\n") -> None:
        (self.files / "env").mkdir(exist_ok=True)
        (self.files / "env/AGENTS.md").write_text(text)
        agentfiles.commit(self.files, "env", "feat(env): change")

    def head(self) -> str:
        return git("rev-parse", "HEAD", cwd=self.files)

    def recorded(self) -> str:
        return git("rev-parse", "main:agent-files", cwd=self.dotfiles_origin)


@pytest.fixture
def machine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Machine:
    write_gitconfig(Path.home())
    dotfiles_origin = make_origin(tmp_path, "dotfiles")
    files_origin = make_origin(tmp_path, "files")
    production = tmp_path / ".dotfiles"
    git("clone", "-q", dotfiles_origin, production)
    git("submodule", "add", "-q", "-b", "main", files_origin, "agent-files", cwd=production)
    git("commit", "-qm", "add agent-files", cwd=production)
    git("push", "-q", "origin", "main", cwd=production)
    monkeypatch.setattr(paths, "PRODUCTION", production)
    return Machine(production, production / "agent-files", dotfiles_origin, files_origin)


def test_a_commit_is_pushed_and_recorded_on_origin_main(machine: Machine) -> None:
    machine.change()
    assert git("rev-parse", "main", cwd=machine.files_origin) == machine.head()
    assert machine.recorded() == machine.head()
    log = git("log", "-1", "--format=%B", "main", cwd=machine.dotfiles_origin)
    assert log == "chore(agent-files): bump overlay"
    assert git("rev-parse", "HEAD", cwd=machine.production) == git(
        "rev-parse", "main", cwd=machine.dotfiles_origin
    )
    assert git("status", "--porcelain", cwd=machine.production) == ""


def test_production_on_another_branch_is_left_alone(machine: Machine) -> None:
    git("switch", "-qc", "wip", cwd=machine.production)
    (machine.production / "local").write_text("mine\n")
    git("add", "local", cwd=machine.production)
    git("commit", "-qm", "local work", cwd=machine.production)
    before = git("rev-parse", "HEAD", cwd=machine.production)
    machine.change()
    assert machine.recorded() == machine.head()
    assert git("rev-parse", "HEAD", cwd=machine.production) == before
    assert "local" not in git("ls-tree", "--name-only", "main", cwd=machine.dotfiles_origin)


def test_production_behind_origin_is_not_moved(tmp_path: Path, machine: Machine) -> None:
    other = tmp_path / "other"
    git("clone", "-q", machine.dotfiles_origin, other)
    (other / "new").write_text("merged elsewhere\n")
    git("add", "new", cwd=other)
    git("commit", "-qm", "elsewhere", cwd=other)
    git("push", "-q", "origin", "main", cwd=other)
    before = git("rev-parse", "HEAD", cwd=machine.production)
    machine.change()
    assert machine.recorded() == machine.head()
    assert "new" in git("ls-tree", "--name-only", "main", cwd=machine.dotfiles_origin)
    assert git("rev-parse", "HEAD", cwd=machine.production) == before


def test_a_refused_overlay_push_records_nothing(
    machine: Machine, capsys: pytest.CaptureFixture[str]
) -> None:
    recorded = machine.recorded()
    git("remote", "set-url", "origin", "/nonexistent", cwd=machine.files)
    machine.change()
    assert machine.recorded() == recorded
    assert "could not push" in capsys.readouterr().err


def test_a_refused_parent_push_warns(machine: Machine, capsys: pytest.CaptureFixture[str]) -> None:
    hook = machine.dotfiles_origin / "hooks/pre-receive"
    hook.write_text("#!/bin/sh\nexit 1\n")
    hook.chmod(0o755)
    before = git("rev-parse", "HEAD", cwd=machine.production)
    machine.change()
    assert git("rev-parse", "HEAD", cwd=machine.production) == before
    assert "dotfiles" in capsys.readouterr().err


def test_the_recorded_pointer_never_moves_back(tmp_path: Path, machine: Machine) -> None:
    machine.change()
    ahead = machine.head()
    git("reset", "-q", "--hard", "HEAD~1", cwd=machine.files)
    git("push", "-qf", "origin", "main", cwd=machine.files)
    machine.change("y\n")
    assert machine.recorded() == ahead


def test_another_checkout_leaves_the_dotfiles_alone(
    tmp_path: Path, machine: Machine, monkeypatch: pytest.MonkeyPatch
) -> None:
    scratch = tmp_path / "scratch"
    git("clone", "-q", machine.files_origin, scratch)
    monkeypatch.setenv("DOT_AGENT_FILES", str(scratch))
    recorded = machine.recorded()
    Machine(machine.production, scratch, machine.dotfiles_origin, machine.files_origin).change()
    assert git("rev-parse", "main", cwd=machine.files_origin) == git(
        "rev-parse", "HEAD", cwd=scratch
    )
    assert machine.recorded() == recorded
