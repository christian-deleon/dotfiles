"""Git set up in HOME, stub harness binaries, and a bare-layout project whose worktrees
are in assorted states."""

from __future__ import annotations

import shutil
import subprocess
import time
from pathlib import Path

import pytest

from dotcli.ai import history
from tests.conftest import TmuxServer
from tests.git_fixtures import git, make_bare_project, write_gitconfig

REAL_OPENCODE_DIRS = history.opencode_dirs


@pytest.fixture(autouse=True)
def gitconfig(monkeypatch: pytest.MonkeyPatch) -> None:
    write_gitconfig(Path.home())
    for var in ("GIT_DIR", "GIT_WORK_TREE"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("DOT_NO_FETCH", "1")


@pytest.fixture(autouse=True)
def no_opencode_history(monkeypatch: pytest.MonkeyPatch) -> None:
    """OpenCode keeps its sessions behind its server; the guard would fail a test that
    asked it."""
    monkeypatch.setattr(history, "opencode_dirs", set)

    def no_session(path: Path) -> None:
        return None

    monkeypatch.setattr(history, "opencode_resume_id", no_session)


def wait_for_command(server: TmuxServer, pane: str, name: str) -> None:
    """Wait until the pane's own process is named ``name`` (its shell has exec'd it)."""
    pid = server("display-message", "-p", "-t", pane, "#{pane_pid}")
    deadline = time.monotonic() + 10
    while (
        subprocess.run(
            ["ps", "-o", "ucomm=", "-p", pid], capture_output=True, text=True
        ).stdout.strip()
        != name
    ):
        assert time.monotonic() < deadline, f"{pane} never ran {name}"
        time.sleep(0.05)


def commit(repo: Path, name: str, text: str, message: str) -> str:
    (repo / name).write_text(text)
    git("add", name, cwd=repo)
    git("commit", "-qm", message, cwd=repo)
    return git("rev-parse", "HEAD", cwd=repo)


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """``proj/`` with worktrees:

    - main: the default branch, two commits past the start (a squash of sq, an edit)
    - amber (feat): one commit of its own
    - fresh: detached at the start, an untracked file
    - sq: its one commit squash-merged into main, then edited there
    - cf: one commit that conflicts with main
    - stuck: stopped in a conflicted rebase onto main
    - gone: its folder deleted
    """
    root = make_bare_project(tmp_path)
    main = root / "main"
    commit(root / "amber", "a", "a\n", "add a")
    git("worktree", "add", "-q", "--detach", root / "fresh", "main", cwd=root)
    (root / "fresh/scratch").write_text("x\n")
    for name in ("sq", "cf", "stuck", "gone"):
        git("worktree", "add", "-q", "-b", name, root / name, "main", cwd=root)
    commit(root / "sq", "README", "1\n2\n", "two")
    commit(root / "cf", "README", "cf\n", "cf")
    commit(root / "stuck", "README", "stuck\n", "stuck")
    git("merge", "-q", "--squash", "sq", cwd=main)
    git("commit", "-qm", "squash sq", cwd=main)
    commit(main, "README", "1\nTWO\n", "edit")
    subprocess.run(["git", "rebase", "main"], cwd=root / "stuck", capture_output=True, check=False)
    shutil.rmtree(root / "gone")
    return root
