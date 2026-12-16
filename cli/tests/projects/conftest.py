"""A git-tracked agent-files checkout named by DOT_AGENT_FILES, and git set up in HOME."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.git_fixtures import git, write_gitconfig


@pytest.fixture(autouse=True)
def gitconfig(monkeypatch: pytest.MonkeyPatch) -> None:
    write_gitconfig(Path.home())
    for var in ("GIT_DIR", "GIT_WORK_TREE", "DOT_NO_FETCH", "EDITOR"):
        monkeypatch.delenv(var, raising=False)


@pytest.fixture
def agent_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "agent-files"
    path.mkdir()
    git("init", "-q", path)
    git("commit", "-q", "--allow-empty", "-m", "init", cwd=path)
    monkeypatch.setenv("DOT_AGENT_FILES", str(path))
    return path


def log(agent_files: Path) -> list[str]:
    return git("log", "--format=%s", cwd=agent_files).splitlines()
