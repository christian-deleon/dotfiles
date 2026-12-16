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


def test_worktrees_report_a_lock(tmp_path: Path) -> None:
    root = make_bare_project(tmp_path)
    run_git("worktree", "lock", "--reason", "x", root / "amber", cwd=root)
    assert [(t.path.name, t.locked) for t in git.worktrees(root)] == [
        ("amber", True),
        ("main", False),
    ]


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


# ─── Worktree git dirs and stopped operations ────────────────────────────────


def test_git_dir_of_a_linked_worktree_and_a_clone(tmp_path: Path) -> None:
    root = make_bare_project(tmp_path)
    assert git.git_dir_of(root / "amber") == root / ".git/worktrees/amber"
    clone = make_clone(tmp_path, "solo")
    assert git.git_dir_of(clone) == clone / ".git"


def test_git_dir_of_a_relative_gitfile(tmp_path: Path) -> None:
    root = make_bare_project(tmp_path)
    (root / "amber/.git").write_text("gitdir: ../.git/worktrees/amber\n")
    assert git.git_dir_of(root / "amber") == root / "amber/../.git/worktrees/amber"


def test_git_dir_of_a_folder_outside_git(tmp_path: Path) -> None:
    assert git.git_dir_of(tmp_path) is None


def test_operation_names_what_is_stopped(tmp_path: Path) -> None:
    gitdir = tmp_path / "g"
    gitdir.mkdir()
    assert git.operation(gitdir) is None
    for marker, name in (
        ("BISECT_LOG", "bisect"),
        ("REVERT_HEAD", "revert"),
        ("CHERRY_PICK_HEAD", "cherry-pick"),
        ("MERGE_HEAD", "merge"),
    ):
        (gitdir / marker).touch()
        assert git.operation(gitdir) == name
    (gitdir / "rebase-apply").mkdir()
    assert git.operation(gitdir) == "rebase"


# ─── Integration: is a commit already part of a branch? ──────────────────────


def _commit(repo: Path, name: str, text: str, message: str) -> str:
    (repo / name).write_text(text)
    run_git("add", name, cwd=repo)
    run_git("commit", "-qm", message, cwd=repo)
    return run_git("rev-parse", "HEAD", cwd=repo)


def test_integration_of_an_ancestor(tmp_path: Path) -> None:
    clone = make_clone(tmp_path)
    old = run_git("rev-parse", "HEAD", cwd=clone)
    _commit(clone, "a", "a\n", "a")
    assert git.integration(old, "main", clone) == git.Merge("ancestor", False)
    assert git.integration(old, "main", clone, ahead=0) == git.Merge("ancestor", False)


def test_integration_when_merging_changes_no_tree(tmp_path: Path) -> None:
    clone = make_clone(tmp_path)
    run_git("checkout", "-qb", "feat", cwd=clone)
    head = _commit(clone, "a", "a\n", "add a")
    run_git("checkout", "-q", "main", cwd=clone)
    _commit(clone, "b", "b\n", "add b")
    run_git("cherry-pick", head, cwd=clone)
    assert git.integration(head, "main", clone) == git.Merge("trees", False)


def test_integration_of_a_squash_edited_later(tmp_path: Path) -> None:
    clone = make_clone(tmp_path)
    run_git("checkout", "-qb", "feat", cwd=clone)
    _commit(clone, "README", "1\n2\n", "two")
    head = _commit(clone, "README", "1\n2\n3\n", "three")
    run_git("checkout", "-q", "main", cwd=clone)
    run_git("merge", "-q", "--squash", "feat", cwd=clone)
    run_git("commit", "-qm", "squashed", cwd=clone)
    _commit(clone, "README", "1\n2\nthree\n", "edit")
    assert git.integration(head, "main", clone) == git.Merge("patch", False)


def test_integration_of_cherry_picked_commits(tmp_path: Path) -> None:
    clone = make_clone(tmp_path)
    run_git("checkout", "-qb", "feat", cwd=clone)
    first = _commit(clone, "README", "1\n2\n", "two")
    head = _commit(clone, "other", "x\n", "other")
    run_git("checkout", "-q", "main", cwd=clone)
    _commit(clone, "c", "c\n", "unrelated")
    run_git("cherry-pick", first, head, cwd=clone)
    _commit(clone, "README", "1\nII\n", "edit")
    _commit(clone, "other", "y\n", "edit other")
    assert git.integration(head, "main", clone) == git.Merge("patch", False)


def test_integration_reports_conflicts(tmp_path: Path) -> None:
    clone = make_clone(tmp_path)
    run_git("checkout", "-qb", "feat", cwd=clone)
    head = _commit(clone, "README", "mine\n", "mine")
    run_git("checkout", "-q", "main", cwd=clone)
    _commit(clone, "README", "theirs\n", "theirs")
    assert git.integration(head, "main", clone) == git.Merge(None, True)
    assert git.integration(head, "main", clone, ahead=1) == git.Merge(None, True)


def test_integration_of_new_work(tmp_path: Path) -> None:
    clone = make_clone(tmp_path)
    run_git("checkout", "-qb", "feat", cwd=clone)
    head = _commit(clone, "a", "a\n", "a")
    assert git.integration(head, "main", clone) == git.Merge(None, False)
    assert git.integration(head, "nope", clone) == git.Merge(None, False)


@pytest.mark.parametrize(
    ("version", "ok"),
    [
        ("git version 2.38.0", True),
        ("git version 2.56.1", True),
        ("git version 3.0", True),
        ("git version 2.37.9 (Apple Git-1)", False),
        ("git version 1.99", False),
        ("nonsense", False),
    ],
)
def test_merge_tree_needs_git_2_38(version: str, ok: bool, monkeypatch: pytest.MonkeyPatch) -> None:
    def fake(*args: object, **kwargs: object) -> str:
        return version

    monkeypatch.setattr(git, "_git", fake)
    if ok:
        git.require_merge_tree()
    else:
        with pytest.raises(DotError, match=r"git 2\.38 or newer is required \(found "):
            git.require_merge_tree()


# ─── git a sandbox could have redirected ─────────────────────────────────────


def test_the_safe_config_keeps_settings_already_in_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "user.name")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "bot")
    env = git.safe_env()
    count = int(env["GIT_CONFIG_COUNT"])
    pairs = {env[f"GIT_CONFIG_KEY_{i}"]: env[f"GIT_CONFIG_VALUE_{i}"] for i in range(1, count)}
    assert "GIT_CONFIG_KEY_0" not in env
    assert pairs["core.fsmonitor"] == "false"
    assert pairs["core.hooksPath"] == "/dev/null"
    assert pairs["safe.bareRepository"] == "explicit"


def test_untouched_links_pass(tmp_path: Path) -> None:
    root = make_bare_project(tmp_path / "p")
    (root / "amber/src").mkdir()
    for folder in (root, root / "main", root / "amber", root / "amber/src"):
        git.check_links(folder, root)
    clone = make_clone(tmp_path / "c")
    git.check_links(clone, clone)


def _other_project(tmp_path: Path) -> Path:
    return make_bare_project(tmp_path / "o", "other")


@pytest.mark.parametrize(
    "tamper",
    ["dotgit-elsewhere", "commondir", "gitdir-back", "nested", "nested-bare", "symlink"],
)
def test_redirected_links_are_refused(tmp_path: Path, tamper: str) -> None:
    root = make_bare_project(tmp_path / "p")
    amber = root / "amber"
    folder = amber
    match tamper:
        case "dotgit-elsewhere":
            other = _other_project(tmp_path)
            (amber / ".git").write_text(f"gitdir: {other}/.git/worktrees/amber\n")
        case "commondir":
            fake = tmp_path / "fake"
            run_git("init", "-q", "--bare", fake)
            (root / ".git/worktrees/amber/commondir").write_text(f"{fake}\n")
        case "gitdir-back":
            (root / ".git/worktrees/amber/gitdir").write_text(f"{root}/main/.git\n")
        case "nested":
            other = _other_project(tmp_path)
            folder = amber / "x"
            folder.mkdir()
            (folder / ".git").write_text(f"gitdir: {other}/.git\n")
        case "nested-bare":
            folder = amber / "x"
            run_git("init", "-q", "--bare", folder)
        case _:
            (amber / ".git").unlink()
            (amber / ".git").symlink_to(root / "main/.git")
    with pytest.raises(DotError, match=r"amber.*git links"):
        git.check_links(folder, root)
