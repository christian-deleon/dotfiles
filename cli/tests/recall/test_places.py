from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import quote

import pytest

from dotcli.ai.history import claude_folder_name
from dotcli.recall import places
from tests.git_fixtures import git, make_clone, write_gitconfig

ORIGIN = "git@git.example.com:acme/widget.git"


@pytest.fixture
def widget() -> Path:
    write_gitconfig(Path.home())
    return clone("code/widget", ORIGIN)


def clone(where: str, origin: str) -> Path:
    path = Path.home() / where
    path.parent.mkdir(parents=True, exist_ok=True)
    made = make_clone(path.parent, path.name)
    git("remote", "set-url", "origin", origin, cwd=made)
    return made


def claude(folder: Path | str, session: str = "c") -> None:
    home = Path.home() / ".claude/projects" / claude_folder_name(str(folder))
    home.mkdir(parents=True, exist_ok=True)
    (home / f"{session}-{len(str(folder))}.jsonl").write_text(json.dumps({"cwd": str(folder)}))


def grok(
    folder: Path, *, remote: str | None = None, also: str | None = None, commit: str | None = None
) -> None:
    home = Path.home() / ".grok/sessions" / quote(str(folder), safe="") / "g"
    home.mkdir(parents=True)
    noted = {"git_root_dir": f"{folder}/", "git_remotes": [remote, also], "head_commit": commit}
    (home / "summary.json").write_text(json.dumps(noted if remote or commit else {}))


def look(checkout: Path, *repos: str) -> places.Places:
    return places.look(checkout, repos or ("acme/widget",))


def test_a_second_copy_of_the_repository_is_found(widget: Path) -> None:
    copy = clone("elsewhere/copy", "https://git.example.com/acme/widget")
    other = clone("elsewhere/other", "git@git.example.com:acme/other.git")
    for folder in (widget, copy, copy / "src", other):
        claude(folder)
    found = look(widget)
    assert found.sure == {copy: 2}
    assert found.unsure == {}


def test_folders_used_only_from_groks_desktop_app_are_found(widget: Path) -> None:
    copy = clone("elsewhere/copy", ORIGIN)
    session = Path.home() / ".grok/agent-host-daemon/sessions/d1"
    session.mkdir(parents=True)
    (session / "meta.json").write_text(
        json.dumps({"title": "Leak", "workspacePaths": [str(copy)], "createdAtMs": 1772366400000})
    )
    assert look(widget).sure == {copy: 1}


def test_the_projects_other_repositories_are_found(widget: Path) -> None:
    db = clone("code/widget-db", "git@git.example.com:acme/widget-db.git")
    claude(db)
    assert look(widget).sure == {}
    assert look(widget, "acme/widget", "acme/widget-db").sure == {db: 1}


def test_a_folder_that_is_gone_is_known_by_its_remote_or_a_commit(widget: Path) -> None:
    head = git("rev-parse", "HEAD", cwd=widget).strip()
    old = Path.home() / "old"
    grok(old / "by-remote/widget", remote="https://git.example.com/acme/widget.git")
    grok(old / "by-commit/thing", remote="git@former.example.com:me/thing.git", commit=head)
    grok(old / "stranger", remote="git@git.example.com:acme/other.git", commit="0" * 40)
    assert set(look(widget).sure) == {old / "by-remote/widget", old / "by-commit/thing"}


def test_the_folder_that_held_its_worktrees_stands_for_them_all(widget: Path) -> None:
    old = Path.home() / "old/widget"
    for name in ("main", "fix-leak"):
        grok(old / name, remote=ORIGIN)
    claude(old / "never-seen-by-grok")
    assert look(widget).sure == {old: 3}


def test_a_folder_shared_with_other_projects_never_stands_for_one(widget: Path) -> None:
    old = Path.home() / "old"
    for name in ("widget", "widget-again"):
        grok(old / name, remote=ORIGIN)
    grok(old / "other", remote="git@git.example.com:acme/other.git")
    assert set(look(widget).sure) == {old / "widget", old / "widget-again"}


def test_the_home_folder_never_stands_for_a_project(widget: Path) -> None:
    for name in ("one", "two"):
        grok(Path.home() / name, remote=ORIGIN)
    assert set(look(widget).sure) == {Path.home() / "one", Path.home() / "two"}


def test_a_gone_folder_with_only_the_name_is_a_guess(widget: Path) -> None:
    claude(Path.home() / "old/widget/main")
    claude(Path.home() / "old/widget/topic")
    claude(Path.home() / "old/gadget")
    found = look(widget)
    assert found.sure == {}
    assert found.unsure == {Path.home() / "old/widget": 2}


def test_a_former_address_vouches_for_folders_whose_commits_were_lost(widget: Path) -> None:
    head = git("rev-parse", "HEAD", cwd=widget).strip()
    old, former = Path.home() / "old", "https://former.example.com/me/thing"
    grok(old / "a/kept", remote=former, commit=head)
    grok(old / "b/squashed", remote=former, commit="0" * 40)
    assert set(look(widget).sure) == {old / "a/kept", old / "b/squashed"}


def test_an_upstream_noted_beside_the_origin_is_not_a_former_address(widget: Path) -> None:
    head = git("rev-parse", "HEAD", cwd=widget).strip()
    old, upstream = Path.home() / "old", "https://github.example.com/up/stream"
    grok(old / "a/fork", remote="git@former.example.com:me/fork.git", also=upstream, commit=head)
    grok(old / "b/upstream", remote=upstream, commit="0" * 40)
    assert set(look(widget).sure) == {old / "a/fork"}


def test_commits_of_the_projects_other_repositories_count(widget: Path) -> None:
    db = clone("code/widget-db", "git@git.example.com:acme/widget-db.git")
    (db / "own").write_text("x")
    git("add", "own", cwd=db)
    git("commit", "-qm", "own", cwd=db)
    claude(db)
    gone = Path.home() / "old/db"
    grok(
        gone,
        remote="git@former.example.com:me/db.git",
        commit=git("rev-parse", "HEAD", cwd=db).strip(),
    )
    assert set(look(widget, "acme/widget", "acme/widget-db").sure) == {db, gone}


def test_a_folder_still_in_use_never_stands_for_its_contents(widget: Path) -> None:
    kept = Path.home() / "kept"
    kept.mkdir()
    for name in ("one", "two"):
        grok(kept / name, remote=ORIGIN)
    assert set(look(widget).sure) == {kept / "one", kept / "two"}
