"""Git set up in HOME and a bare-layout project with three worktrees."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.git_fixtures import git, make_bare_project, write_gitconfig


@pytest.fixture(autouse=True)
def gitconfig(monkeypatch: pytest.MonkeyPatch) -> None:
    write_gitconfig(Path.home())
    for var in ("GIT_DIR", "GIT_WORK_TREE"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("DOT_NO_FETCH", "1")


@pytest.fixture
def proj(tmp_path: Path) -> Path:
    """``proj/`` with worktrees main, amber (branch feat) and cobalt (detached)."""
    root = make_bare_project(tmp_path)
    git("worktree", "add", "-q", "--detach", root / "cobalt", "main", cwd=root)
    return root
