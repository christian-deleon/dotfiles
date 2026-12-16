from __future__ import annotations

from pathlib import Path

import pytest

from dotcli.core import git
from dotcli.core.errors import DotError
from tests.git_fixtures import git as run_git
from tests.git_fixtures import make_bare_project, make_clone, write_gitconfig


@pytest.fixture(autouse=True)
def gitconfig(monkeypatch: pytest.MonkeyPatch) -> None:
    write_gitconfig(Path.home())
    for var in ("GIT_DIR", "GIT_WORK_TREE", "DOT_NO_FETCH"):
        monkeypatch.delenv(var, raising=False)


def test_common_dir_outside_a_repository_fails(tmp_path: Path) -> None:
    with pytest.raises(DotError, match="not inside a git repository"):
        git.common_dir(tmp_path)


def test_a_linked_worktree_shares_the_bare_common_dir(tmp_path: Path) -> None:
    root = make_bare_project(tmp_path)
    assert git.common_dir(root / "amber") == root / ".git"
    assert git.toplevel(root / "amber") == root / "amber"
    assert git.toplevel(root) is None
    assert git.is_bare(root / ".git")


def test_a_clone_is_not_bare(tmp_path: Path) -> None:
    clone = make_clone(tmp_path)
    (clone / "sub").mkdir()
    assert git.common_dir(clone / "sub") == clone / ".git"
    assert git.toplevel(clone / "sub") == clone
    assert not git.is_bare(clone / ".git")


def test_worktrees_leave_the_bare_entry_out(tmp_path: Path) -> None:
    root = make_bare_project(tmp_path)
    trees = git.worktrees(root)
    assert [(t.path, t.branch) for t in trees] == [
        (root / "amber", "feat"),
        (root / "main", "main"),
    ]
    assert all(len(t.head) == 40 for t in trees)


def test_worktrees_report_a_detached_head_and_spaces(tmp_path: Path) -> None:
    clone = make_clone(tmp_path)
    run_git("worktree", "add", "-q", "--detach", tmp_path / "a b", cwd=clone)
    trees = git.worktrees(clone)
    assert [(t.path, t.branch) for t in trees] == [(clone, "main"), (tmp_path / "a b", None)]


def test_git_path_is_absolute_and_shared(tmp_path: Path) -> None:
    root = make_bare_project(tmp_path)
    assert git.git_path("info/exclude", root / "amber") == root / ".git/info/exclude"


def test_is_tracked(tmp_path: Path) -> None:
    clone = make_clone(tmp_path)
    (clone / "loose").write_text("x")
    assert git.is_tracked(clone, "README")
    assert not git.is_tracked(clone, "loose")


# ─── Default branch ───────────────────────────────────────────────────────────


def test_default_branch_follows_origin_head(tmp_path: Path) -> None:
    clone = make_clone(tmp_path)
    run_git("checkout", "-qb", "trunk", cwd=clone)
    run_git("push", "-q", "origin", "trunk", cwd=clone)
    run_git("remote", "set-head", "origin", "trunk", cwd=clone)
    assert git.default_branch(clone) == "trunk"


def test_default_branch_falls_back_to_main_then_master(tmp_path: Path) -> None:
    repo = tmp_path / "r"
    run_git("init", "-q", "-b", "master", repo)
    run_git("commit", "-q", "--allow-empty", "-m", "x", cwd=repo)
    run_git("checkout", "-qb", "work", cwd=repo)
    assert git.default_branch(repo) == "master"
    run_git("branch", "main", cwd=repo)
    assert git.default_branch(repo) == "main"


def test_default_branch_falls_back_to_the_common_head(tmp_path: Path) -> None:
    repo = tmp_path / "r"
    run_git("init", "-q", "-b", "trunk", repo)
    run_git("commit", "-q", "--allow-empty", "-m", "x", cwd=repo)
    assert git.default_branch(repo) == "trunk"


def test_default_branch_of_a_bare_project_root(tmp_path: Path) -> None:
    root = make_bare_project(tmp_path)
    assert git.default_branch(root) == "main"


def test_fetch_origin_is_skipped_with_dot_no_fetch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clone = make_clone(tmp_path)
    seed = tmp_path / "proj-origin-seed"
    (seed / "README").write_text("2\n")
    run_git("commit", "-qam", "two", cwd=seed)
    run_git("push", "-q", "origin", "main", cwd=seed)
    monkeypatch.setenv("DOT_NO_FETCH", "1")
    git.fetch_origin(clone)
    assert run_git("rev-parse", "origin/main", cwd=clone) != run_git("rev-parse", "HEAD", cwd=seed)
    monkeypatch.delenv("DOT_NO_FETCH")
    git.fetch_origin(clone)
    assert run_git("rev-parse", "origin/main", cwd=clone) == run_git("rev-parse", "HEAD", cwd=seed)


def test_fetch_origin_without_origin_does_nothing(tmp_path: Path) -> None:
    repo = tmp_path / "r"
    run_git("init", "-q", repo)
    git.fetch_origin(repo)


def test_fetch_origin_warns_when_it_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clone = make_clone(tmp_path)
    run_git("remote", "set-url", "origin", tmp_path / "gone.git", cwd=clone)
    git.fetch_origin(clone)
    assert "dot: could not fetch origin; using local refs" in capsys.readouterr().err


def test_fetch_origin_sets_a_missing_origin_head(tmp_path: Path) -> None:
    clone = make_clone(tmp_path)
    run_git("remote", "set-head", "origin", "-d", cwd=clone)
    git.fetch_origin(clone)
    assert run_git("symbolic-ref", "refs/remotes/origin/HEAD", cwd=clone).endswith("origin/main")


def _advance_origin(tmp_path: Path, clone: Path) -> str:
    seed = tmp_path / "proj-origin-seed"
    (seed / "README").write_text("2\n")
    run_git("commit", "-qam", "two", cwd=seed)
    run_git("push", "-q", "origin", "main", cwd=seed)
    run_git("fetch", "-q", "origin", cwd=clone)
    return run_git("rev-parse", "origin/main", cwd=clone)


def test_sync_default_fast_forwards_a_branch_not_checked_out(tmp_path: Path) -> None:
    clone = make_clone(tmp_path)
    run_git("checkout", "-qb", "work", cwd=clone)
    tip = _advance_origin(tmp_path, clone)
    assert git.sync_default("main", clone) == "refs/heads/main"
    assert run_git("rev-parse", "main", cwd=clone) == tip


def test_sync_default_leaves_a_checked_out_branch_behind(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clone = make_clone(tmp_path)
    _advance_origin(tmp_path, clone)
    assert git.sync_default("main", clone) == "refs/remotes/origin/main"
    assert (
        "dot: main is checked out in a folder and behind origin; left as is, "
        "starting from origin/main" in capsys.readouterr().err
    )


def test_sync_default_leaves_a_diverged_branch(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    clone = make_clone(tmp_path)
    run_git("commit", "-q", "--allow-empty", "-m", "mine", cwd=clone)
    run_git("checkout", "-qb", "work", cwd=clone)
    _advance_origin(tmp_path, clone)
    assert git.sync_default("main", clone) == "refs/remotes/origin/main"
    assert (
        "dot: main has 1 commit(s) not on origin/main and is behind it; left as is, "
        "starting from origin/main" in capsys.readouterr().err
    )


def test_sync_default_keeps_a_branch_ahead_or_local(tmp_path: Path) -> None:
    clone = make_clone(tmp_path)
    run_git("commit", "-q", "--allow-empty", "-m", "mine", cwd=clone)
    assert git.sync_default("main", clone) == "refs/heads/main"
    run_git("branch", "solo", cwd=clone)
    assert git.sync_default("solo", clone) == "refs/heads/solo"


def test_sync_default_creates_a_missing_local_branch(tmp_path: Path) -> None:
    clone = make_clone(tmp_path)
    run_git("checkout", "-q", "--detach", cwd=clone)
    run_git("branch", "-D", "main", cwd=clone)
    assert git.sync_default("main", clone) == "refs/heads/main"
    assert run_git("rev-parse", "main", cwd=clone) == run_git("rev-parse", "origin/main", cwd=clone)


def test_sync_default_without_the_branch_anywhere_fails(tmp_path: Path) -> None:
    clone = make_clone(tmp_path)
    with pytest.raises(DotError, match="no branch nope here or on origin"):
        git.sync_default("nope", clone)
