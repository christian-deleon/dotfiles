"""Git in a sandboxed project, from the host: dot refuses a folder whose git links a
sandbox could have pointed at a git dir of its making."""

from __future__ import annotations

from pathlib import Path

import pytest

from dotcli.core.errors import DotError
from dotcli.projects.project import Project
from dotcli.sb import state
from dotcli.wt import roster
from tests.git_fixtures import make_bare_project


def _redirect(worktree: Path, tmp_path: Path) -> None:
    other = make_bare_project(tmp_path / "o", "other")
    (worktree / ".git").write_text(f"gitdir: {other}/.git/worktrees/amber\n")


def test_a_recorded_root_covers_its_folders(proj: Path, tmp_path: Path) -> None:
    state.ensure("my-proj", proj)
    assert state.covering(proj / "amber/src") == proj
    assert state.covering(proj) == proj
    assert state.covering(tmp_path / "elsewhere") is None


def test_the_project_is_not_worked_out_from_redirected_links(proj: Path, tmp_path: Path) -> None:
    _redirect(proj / "amber", tmp_path)
    assert Project.detect(proj / "amber").name == "other"
    state.ensure("my-proj", proj)
    with pytest.raises(DotError, match="amber: its git links"):
        Project.detect(proj / "amber")
    assert Project.detect(proj / "main").name == "My.Proj"


def test_the_roster_refuses_a_redirected_worktree(
    proj: Path, tmp_path: Path, tmux_absent: Path
) -> None:
    state.ensure("my-proj", proj)
    project = Project.detect(proj / "main")
    assert len(roster.load(project, fast=True)) == 2
    _redirect(proj / "amber", tmp_path)
    with pytest.raises(DotError, match="amber: its git links"):
        roster.load(project, fast=True)
