from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from dotcli.core import changes
from dotcli.engine import gitops


def git(*args: str | Path, cwd: Path | None = None) -> str:
    return subprocess.run(
        ["git", *map(str, args)], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


@pytest.fixture(autouse=True)
def gitconfig(monkeypatch: pytest.MonkeyPatch) -> None:
    home = Path.home()
    (home / ".gitconfig").write_text(
        "[user]\n\tname = T\n\temail = t@example.com\n"
        "[init]\n\tdefaultBranch = main\n"
        '[protocol "file"]\n\tallow = always\n'
    )
    for var in ("SSH_AUTH_SOCK", "GIT_SSH_COMMAND", "GIT_DIR", "GIT_WORK_TREE"):
        monkeypatch.delenv(var, raising=False)


def make_origin(tmp_path: Path, name: str) -> tuple[Path, Path]:
    """A bare origin and a work clone with one commit pushed."""
    bare = tmp_path / f"{name}.git"
    git("init", "--bare", "-q", bare)
    work = tmp_path / f"{name}-work"
    git("clone", "-q", bare, work)
    (work / "file").write_text("1\n")
    git("add", "file", cwd=work)
    git("commit", "-qm", "one", cwd=work)
    git("push", "-q", "origin", "main", cwd=work)
    return bare, work


def commit(work: Path, text: str) -> None:
    (work / "file").write_text(text)
    git("commit", "-qam", text.strip(), cwd=work)
    git("push", "-q", "origin", "main", cwd=work)


# ─── Remotes ──────────────────────────────────────────────────────────────────


def test_split_remote_fetches_https_and_pushes_ssh(tmp_path: Path) -> None:
    repo = tmp_path / "dotfiles"
    git("init", "-q", repo)
    git("remote", "add", "origin", "git@github.com:me/dotfiles.git", cwd=repo)
    owner, ssh_push = gitops.split_remote(repo, repo)
    assert (owner, ssh_push) == ("me", True)
    assert git("config", "remote.origin.url", cwd=repo) == "https://github.com/me/dotfiles.git"
    assert git("config", "remote.origin.pushurl", cwd=repo) == "git@github.com:me/dotfiles.git"
    assert changes.RECORDER.entries == ["push dotfiles over SSH", "fetch dotfiles over HTTPS"]
    assert gitops.split_remote(repo, repo) == ("me", True)
    assert len(changes.RECORDER.entries) == 2


def test_split_remote_leaves_https_without_ssh_push_mode(tmp_path: Path) -> None:
    repo = tmp_path / "theme"
    git("init", "-q", repo)
    git("remote", "add", "origin", "https://github.com/me/theme", cwd=repo)
    assert gitops.split_remote(repo, tmp_path / "dotfiles") == ("me", False)
    assert subprocess.run(
        ["git", "-C", repo, "config", "remote.origin.pushurl"], capture_output=True
    ).returncode
    gitops.split_remote(repo, tmp_path / "dotfiles", ssh_push=True)
    assert git("config", "remote.origin.pushurl", cwd=repo) == "git@github.com:me/theme.git"


def test_split_remote_ignores_other_hosts(tmp_path: Path) -> None:
    repo = tmp_path / "r"
    git("init", "-q", repo)
    git("remote", "add", "origin", "git@gitlab.com:me/r.git", cwd=repo)
    assert gitops.split_remote(repo, repo) == ("", False)
    assert changes.RECORDER.entries == []


# ─── Pull ─────────────────────────────────────────────────────────────────────


def test_pull_rebases_and_reports(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _, work = make_origin(tmp_path, "dot")
    clone = tmp_path / "clone"
    git("clone", "-q", tmp_path / "dot.git", clone)
    before = git("rev-parse", "HEAD", cwd=clone)
    commit(work, "2\n")
    assert gitops.pull(clone)
    assert git("rev-parse", "HEAD", cwd=clone) != before
    gitops.report_pull(clone, before)
    err = capsys.readouterr().err
    assert "1 new commit(s) from upstream:" in err
    assert "1 file(s) changed by them:" in err


def test_pull_fails_without_upstream(tmp_path: Path) -> None:
    repo = tmp_path / "r"
    git("init", "-q", repo)
    assert not gitops.pull(repo)


def test_ensure_clean_passes_a_clean_repo(tmp_path: Path) -> None:
    _, work = make_origin(tmp_path, "dot")
    assert gitops.ensure_clean(work)


# ─── Submodules ───────────────────────────────────────────────────────────────


@pytest.fixture
def superproject(tmp_path: Path) -> tuple[Path, Path, Path]:
    """A dotfiles clone with a pinned public submodule and a branch-tracking one."""
    _, pub_work = make_origin(tmp_path, "pub")
    _, priv_work = make_origin(tmp_path, "priv")
    _, top = make_origin(tmp_path, "top")
    git("submodule", "add", "-q", tmp_path / "pub.git", "pub", cwd=top)
    git("submodule", "add", "-q", "-b", "main", tmp_path / "priv.git", "priv", cwd=top)
    git("commit", "-qm", "subs", cwd=top)
    (Path.home() / ".ssh").mkdir()
    (Path.home() / ".ssh" / "id_test").write_text("")
    return top, pub_work, priv_work


def test_gitmodules_lists_paths_urls_and_branches(
    superproject: tuple[Path, Path, Path], tmp_path: Path
) -> None:
    top, _, _ = superproject
    mods = gitops.gitmodules(top)
    assert [(m.path, m.branch) for m in mods] == [("pub", ""), ("priv", "main")]
    assert mods[0].url == str(tmp_path / "pub.git")


def test_update_submodules_moves_both_kinds(superproject: tuple[Path, Path, Path]) -> None:
    top, pub_work, priv_work = superproject
    commit(pub_work, "pub2\n")
    commit(priv_work, "priv2\n")
    gitops.update_submodules(top)
    assert (top / "pub" / "file").read_text() == "pub2\n"
    assert (top / "priv" / "file").read_text() == "priv2\n"
    assert git("symbolic-ref", "--short", "HEAD", cwd=top / "priv") == "main"
    assert sorted(changes.RECORDER.entries) == ["updated priv", "updated pub"]


def test_update_submodules_keeps_local_commits(
    superproject: tuple[Path, Path, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    top, _, priv_work = superproject
    git("checkout", "-q", "main", cwd=top / "priv")
    (top / "priv" / "mine").write_text("x")
    git("add", "mine", cwd=top / "priv")
    git("commit", "-qm", "local", cwd=top / "priv")
    commit(priv_work, "priv2\n")
    gitops.update_submodules(top)
    assert "has commits that are not on origin/main" in capsys.readouterr().err


def test_update_submodules_skips_private_without_ssh(
    superproject: tuple[Path, Path, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    top, _, priv_work = superproject
    (Path.home() / ".ssh" / "id_test").unlink()
    commit(priv_work, "priv2\n")
    gitops.update_submodules(top)
    assert "No SSH agent or key" in capsys.readouterr().err
    assert (top / "priv" / "file").read_text() == "1\n"


def test_restore_deleted_checks_out_missing_files(
    superproject: tuple[Path, Path, Path],
) -> None:
    top, _, _ = superproject
    (top / "priv" / "file").unlink()
    gitops.restore_deleted(top, "priv")
    assert (top / "priv" / "file").read_text() == "1\n"
