from __future__ import annotations

from pathlib import Path

import pytest

from dotcli.core import paths
from dotcli.core.errors import DotError
from dotcli.projects.project import Project
from tests.git_fixtures import make_bare_project, make_clone


def test_detect_outside_a_repository_fails(tmp_path: Path) -> None:
    with pytest.raises(DotError, match="not inside a git repository"):
        Project.detect(tmp_path)


def test_a_bare_layout_is_named_after_the_folder_holding_its_git_dir(
    tmp_path: Path, agent_files: Path
) -> None:
    root = make_bare_project(tmp_path, "athena")
    for cwd, top in ((root / "amber", root / "amber"), (root, None)):
        project = Project.detect(cwd)
        assert project.root == root
        assert project.name == "athena"
        assert project.bare
        assert project.top == top
        assert project.home == agent_files / "projects/athena"
    assert Project.detect(root / "amber").worktrees() == [root / "amber", root / "main"]


def test_a_clone_is_its_own_root(tmp_path: Path) -> None:
    clone = make_clone(tmp_path, "solo")
    (clone / "deep").mkdir()
    project = Project.detect(clone / "deep")
    assert (project.root, project.name, project.bare, project.top) == (clone, "solo", False, clone)
    assert project.worktrees() == [clone]


def test_the_default_agent_files_is_the_production_submodule(tmp_path: Path) -> None:
    clone = make_clone(tmp_path, "solo")
    assert Project.detect(clone).home == paths.PRODUCTION / "agent-files/projects/solo"


def test_state_dir_is_created_in_the_common_dir(tmp_path: Path) -> None:
    root = make_bare_project(tmp_path)
    state = Project.detect(root / "main").state_dir()
    assert state == root / ".git/orchestrate"
    assert state.is_dir()


# ─── Profile lookup ───────────────────────────────────────────────────────────


@pytest.fixture
def clone(tmp_path: Path, agent_files: Path) -> Path:
    return make_clone(tmp_path, "solo")


def test_no_profile(clone: Path) -> None:
    project = Project.detect(clone)
    assert project.profile() is None
    assert project.legacy_profile() is None


def test_the_private_home_profile_is_the_last_resort(clone: Path, agent_files: Path) -> None:
    home = agent_files / "projects/solo"
    home.mkdir(parents=True)
    (home / "profile.md").write_text("home\n")
    assert Project.detect(clone).profile() == (home / "profile.md", "private home")


def test_a_profile_beside_the_linked_agents_md_comes_second(
    clone: Path, agent_files: Path, tmp_path: Path
) -> None:
    (agent_files / "projects/solo").mkdir(parents=True)
    (agent_files / "projects/solo/profile.md").write_text("home\n")
    overlay = tmp_path / "elsewhere"
    overlay.mkdir()
    (overlay / "AGENTS.md").write_text("x\n")
    (overlay / "profile.md").write_text("overlay\n")
    (clone / "AGENTS.md").symlink_to(overlay / "AGENTS.md")
    assert Project.detect(clone).profile() == (overlay / "profile.md", "overlay")


def test_a_linked_agents_md_without_a_profile_beside_it_falls_through(
    clone: Path, tmp_path: Path
) -> None:
    (tmp_path / "AGENTS.md").write_text("x\n")
    (clone / "AGENTS.md").symlink_to(tmp_path / "AGENTS.md")
    assert Project.detect(clone).profile() is None


def test_the_worktree_profile_wins(clone: Path, agent_files: Path, tmp_path: Path) -> None:
    (agent_files / "projects/solo").mkdir(parents=True)
    (agent_files / "projects/solo/profile.md").write_text("home\n")
    (clone / ".agents").mkdir()
    (clone / ".agents/profile.md").write_text("repo\n")
    assert Project.detect(clone).profile() == (clone / ".agents/profile.md", "worktree")


def test_at_a_bare_root_the_root_stands_in_for_the_worktree(
    tmp_path: Path, agent_files: Path
) -> None:
    root = make_bare_project(tmp_path)
    (root / ".agents").mkdir()
    (root / ".agents/profile.md").write_text("root\n")
    assert Project.detect(root).profile() == (root / ".agents/profile.md", "worktree")
    assert Project.detect(root / "main").profile() is None


def test_legacy_profile_section(clone: Path) -> None:
    (clone / "AGENTS.md").write_bytes(
        b"# Proj\n\nintro\n\n## Project profile  \n\n- Kind: work\n\n\n"
        b"### Sub\n- x\n## Next\nafter\n## Project profile\nagain\n"
    )
    assert Project.detect(clone).legacy_profile() == (
        b"## Project profile  \n\n- Kind: work\n\n\n### Sub\n- x\n"
    )


def test_legacy_profile_needs_the_exact_heading(clone: Path) -> None:
    (clone / "AGENTS.md").write_text("## Project profiles\nx\n### Project profile\n")
    assert Project.detect(clone).legacy_profile() is None
