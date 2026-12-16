from __future__ import annotations

from pathlib import Path

import pytest

from dotcli.core import paths
from dotcli.core.errors import DotError
from dotcli.projects import overlay
from dotcli.projects.project import Project
from tests.git_fixtures import git, make_bare_project, make_clone, make_origin
from tests.projects.conftest import log

BLOCK = "# >>> dot-agent-files >>>\nAGENTS.md\nCLAUDE.md\n# <<< dot-agent-files <<<\n"


@pytest.fixture
def root(tmp_path: Path) -> Path:
    return make_bare_project(tmp_path, "athena")


def entry(agent_files: Path, name: str = "athena", text: str = "private\n") -> Path:
    src = agent_files / "projects" / name / "AGENTS.md"
    src.parent.mkdir(parents=True, exist_ok=True)
    src.write_text(text)
    return src


def exclude(root: Path) -> str:
    return (root / ".git/info/exclude").read_text()


def test_list_projects(agent_files: Path) -> None:
    for name in ("zeta", "alpha", ".hidden"):
        (agent_files / "projects" / name).mkdir(parents=True)
    (agent_files / "projects/file").write_text("")
    assert overlay.list_projects() == ["alpha", "zeta"]


def test_list_projects_without_the_folder(agent_files: Path) -> None:
    assert overlay.list_projects() == []


# ─── link ─────────────────────────────────────────────────────────────────────


def test_link_points_every_worktree_at_the_entry(root: Path, agent_files: Path) -> None:
    src = entry(agent_files)
    before = exclude(root)
    (root / "main/CLAUDE.md").symlink_to("AGENTS.md")
    overlay.link(Project.detect(root / "amber"), None)
    for wt in ("main", "amber"):
        assert str((root / wt / "AGENTS.md").readlink()) == str(src)
    assert not (root / "main/CLAUDE.md").is_symlink()
    assert exclude(root) == before + BLOCK
    overlay.link(Project.detect(root / "amber"), None)
    assert exclude(root) == before + BLOCK
    assert git("status", "--porcelain", cwd=root / "main") == ""


def test_link_by_name_uses_another_entry(root: Path, agent_files: Path) -> None:
    src = entry(agent_files, "other")
    overlay.link(Project.detect(root / "main"), "other")
    assert str((root / "main/AGENTS.md").readlink()) == str(src)


def test_implicit_link_without_an_entry_skips(
    root: Path, agent_files: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    overlay.link(Project.detect(root / "main"), None)
    assert "agent-files: no entry for athena — skipping" in capsys.readouterr().err
    assert not (root / "main/AGENTS.md").exists()
    assert not (agent_files / "projects").exists()


def test_explicit_link_without_an_entry_fails(
    root: Path, agent_files: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    entry(agent_files, "zeta")
    entry(agent_files, "alpha")
    with pytest.raises(DotError, match="No project in agent-files: athena"):
        overlay.link(Project.detect(root / "main"), "athena")
    assert "Available: alpha zeta" in capsys.readouterr().err


def test_link_renames_a_lone_claude_md_in_the_entry(root: Path, agent_files: Path) -> None:
    old = agent_files / "projects/athena/CLAUDE.md"
    old.parent.mkdir(parents=True)
    old.write_text("legacy\n")
    git("add", "-A", cwd=agent_files)
    git("commit", "-qm", "seed", cwd=agent_files)
    overlay.link(Project.detect(root / "main"), None)
    src = agent_files / "projects/athena/AGENTS.md"
    assert src.read_text() == "legacy\n"
    assert not old.exists()
    assert log(agent_files)[0] == "chore(athena): rename CLAUDE.md to AGENTS.md"
    assert str((root / "amber/AGENTS.md").readlink()) == str(src)


def test_link_imports_an_untracked_agents_md(root: Path, agent_files: Path) -> None:
    (root / "amber/AGENTS.md").write_text("mine\n")
    (root / "amber/CLAUDE.md").write_text("old\n")
    overlay.link(Project.detect(root / "amber"), None)
    src = agent_files / "projects/athena/AGENTS.md"
    assert src.read_text() == "mine\n"
    assert log(agent_files)[0] == "feat(athena): import agent file from project"
    assert str((root / "amber/AGENTS.md").readlink()) == str(src)
    assert not (root / "amber/CLAUDE.md").exists()
    assert str((root / "main/AGENTS.md").readlink()) == str(src)


def test_link_imports_a_lone_untracked_claude_md(root: Path, agent_files: Path) -> None:
    (root / "amber/CLAUDE.md").write_text("old\n")
    overlay.link(Project.detect(root / "amber"), "athena")
    assert (agent_files / "projects/athena/AGENTS.md").read_text() == "old\n"
    assert not (root / "amber/CLAUDE.md").exists()


def test_implicit_link_skips_a_project_that_tracks_its_own_file(
    tmp_path: Path, agent_files: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clone = make_clone(tmp_path, "athena")
    (clone / "AGENTS.md").write_text("tracked\n")
    git("add", "AGENTS.md", cwd=clone)
    git("commit", "-qm", "agents", cwd=clone)
    entry(agent_files)
    overlay.link(Project.detect(clone), None)
    assert "already exists (tracked or unmanaged) — skipping" in capsys.readouterr().err
    assert (clone / "AGENTS.md").read_text() == "tracked\n"
    with pytest.raises(DotError, match="is tracked in this repo — refusing to overwrite"):
        overlay.link(Project.detect(clone), "athena")


def test_explicit_link_refuses_an_unmanaged_file(root: Path, agent_files: Path) -> None:
    entry(agent_files)
    (root / "main/AGENTS.md").write_text("hand\n")
    with pytest.raises(
        DotError, match="exists and is not managed by dot project — refusing to overwrite"
    ):
        overlay.link(Project.detect(root / "amber"), "athena")
    assert not (root / "amber/AGENTS.md").exists()


# ─── unlink, status ───────────────────────────────────────────────────────────


def test_unlink_removes_only_managed_links(
    root: Path, agent_files: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    entry(agent_files)
    before = exclude(root)
    overlay.link(Project.detect(root / "main"), None)
    (root / "main/CLAUDE.md").symlink_to("AGENTS.md")
    (root / "amber/CLAUDE.md").symlink_to(tmp_path / "foreign.md")
    overlay.unlink(Project.detect(root / "main"))
    assert not (root / "main/AGENTS.md").is_symlink()
    assert not (root / "main/CLAUDE.md").is_symlink()
    assert not (root / "amber/AGENTS.md").is_symlink()
    assert (root / "amber/CLAUDE.md").is_symlink()
    assert exclude(root) == before
    capsys.readouterr()
    overlay.unlink(Project.detect(root / "main"))
    assert "Nothing to unlink" in capsys.readouterr().err


def test_status(root: Path, agent_files: Path, tmp_path: Path) -> None:
    src = entry(agent_files)
    overlay.link(Project.detect(root / "main"), None)
    (root / "amber/AGENTS.md").unlink()
    (root / "amber/AGENTS.md").write_text("x")
    (root / "amber/CLAUDE.md").symlink_to(tmp_path / "foreign.md")
    assert overlay.status(Project.detect(root / "main")) == [
        f"Agent files for {root} (2 worktree(s)):",
        "",
        f"  {root / 'amber'}",
        "    ! AGENTS.md  (regular file, not managed)",
        f"    ! CLAUDE.md  → {tmp_path / 'foreign.md'} (unmanaged symlink)",
        "",
        f"  {root / 'main'}",
        f"    ✓ AGENTS.md  → {src}",
        "    - CLAUDE.md  (absent)",
        "",
        "  ✓ .git/info/exclude has dot-agent-files block",
    ]


def test_status_without_a_block(tmp_path: Path, agent_files: Path) -> None:
    clone = make_clone(tmp_path, "solo")
    assert overlay.status(Project.detect(clone))[-1] == (
        "  - .git/info/exclude has no dot-agent-files block"
    )


# ─── init ─────────────────────────────────────────────────────────────────────


def test_init_scaffolds_an_empty_agents_md_and_links_it(root: Path, agent_files: Path) -> None:
    overlay.init(Project.detect(root / "main"))
    src = agent_files / "projects/athena/AGENTS.md"
    assert src.read_text() == ""
    assert log(agent_files)[0] == "feat(athena): scaffold project agent file"
    assert str((root / "amber/AGENTS.md").readlink()) == str(src)
    overlay.init(Project.detect(root / "main"))
    assert len(log(agent_files)) == 2


def test_init_imports_an_untracked_file_instead(root: Path, agent_files: Path) -> None:
    (root / "main/AGENTS.md").write_text("mine\n")
    overlay.init(Project.detect(root / "main"))
    assert (agent_files / "projects/athena/AGENTS.md").read_text() == "mine\n"
    assert log(agent_files)[0] == "feat(athena): import agent file from project"


def test_init_refuses_a_tracked_file_before_creating_anything(
    tmp_path: Path, agent_files: Path
) -> None:
    clone = make_clone(tmp_path, "athena")
    (clone / "AGENTS.md").write_text("tracked\n")
    git("add", "AGENTS.md", cwd=clone)
    git("commit", "-qm", "agents", cwd=clone)
    with pytest.raises(DotError, match="is tracked in this repo"):
        overlay.init(Project.detect(clone))
    assert not (agent_files / "projects/athena").exists()


# ─── pull ─────────────────────────────────────────────────────────────────────


@pytest.fixture
def remote_agent_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    origin = make_origin(tmp_path, "af")
    checkout = tmp_path / "agent-files"
    git("clone", "-q", origin, checkout)
    monkeypatch.setenv("DOT_AGENT_FILES", str(checkout))
    monkeypatch.setattr(paths, "PRODUCTION", tmp_path / "no-dotfiles")
    return checkout, tmp_path / "af-seed"


def test_pull_fast_forwards_agent_files(remote_agent_files: tuple[Path, Path]) -> None:
    checkout, seed = remote_agent_files
    (seed / "README").write_text("2\n")
    git("commit", "-qam", "two", cwd=seed)
    git("push", "-q", "origin", "main", cwd=seed)
    overlay.pull()
    assert (checkout / "README").read_text() == "2\n"


def test_pull_fails_when_it_cannot_fast_forward(
    remote_agent_files: tuple[Path, Path],
) -> None:
    checkout, seed = remote_agent_files
    (seed / "README").write_text("2\n")
    git("commit", "-qam", "two", cwd=seed)
    git("push", "-q", "origin", "main", cwd=seed)
    git("commit", "-q", "--allow-empty", "-m", "local", cwd=checkout)
    with pytest.raises(DotError, match="Could not update agent-files"):
        overlay.pull()
