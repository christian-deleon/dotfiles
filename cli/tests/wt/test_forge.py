"""Merged requests on origin's forge, through stub forge CLIs."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from dotcli.wt import forge
from tests.conftest import system_path
from tests.git_fixtures import git, make_clone


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://github.com/o/r.git", ("github.com", "o/r")),
        ("ssh://git@git.example.org:2222/o/r", ("git.example.org", "o/r")),
        ("git@gitlab.com:g/sub/r.git", ("gitlab.com", "g/sub/r")),
        ("https://github.com", None),
        ("/srv/repos/r.git", None),
    ],
)
def test_origin_host_repo(tmp_path: Path, url: str, expected: tuple[str, str] | None) -> None:
    git("init", "-q", tmp_path)
    git("remote", "add", "origin", url, cwd=tmp_path)
    assert forge.origin_host_repo(tmp_path) == expected


def test_no_origin(tmp_path: Path) -> None:
    git("init", "-q", tmp_path)
    assert forge.origin_host_repo(tmp_path) is None


@pytest.fixture
def clone(tmp_path: Path) -> Path:
    repo = make_clone(tmp_path)
    git("remote", "set-url", "origin", "git@git.example.org:o/r.git", cwd=repo)
    return repo


def fake(folder: Path, name: str, body: str) -> None:
    (folder / name).write_text(f'#!/bin/sh\necho "{name} $*" >> {folder}/calls\n{body}\n')
    (folder / name).chmod(0o755)


def test_gitea_request_by_its_head(
    clone: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bins = tmp_path / "bins"
    bins.mkdir()
    head = git("rev-parse", "HEAD", cwd=clone)
    rows = [
        {"number": 3, "head_sha": "0" * 40, "base": "main"},
        {"number": 4, "head_sha": head, "base": {"ref": "release"}},
    ]
    fake(bins, "gt", f"[ \"$1\" = auth ] && exit 0\necho '{json.dumps(rows)}'")
    monkeypatch.setenv("PATH", system_path(bins))
    found = forge.merged_home(head, "feat", "main", only_default=False, cwd=clone)
    assert found == "release via PR #4"
    assert forge.merged_home(head, "feat", "main", only_default=True, cwd=clone) is None
    calls = (bins / "calls").read_text().splitlines()
    assert calls[:2] == [
        "gt auth status --host git.example.org",
        "gt pr list --host git.example.org -R o/r --state merged --head feat --limit 5 "
        "--json number,head_sha,base",
    ]


def test_gitlab_counts_a_head_that_contains_the_commit(
    clone: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    git("remote", "set-url", "origin", "https://gitlab.com/g/r.git", cwd=clone)
    first = git("rev-parse", "HEAD", cwd=clone)
    git("commit", "-q", "--allow-empty", "-m", "later", cwd=clone)
    later = git("rev-parse", "HEAD", cwd=clone)
    bins = tmp_path / "bins"
    bins.mkdir()
    fake(bins, "glab", f'echo \'[{{"iid": 7, "sha": "{later}", "target_branch": "main"}}]\'')
    monkeypatch.setenv("PATH", system_path(bins))
    assert (
        forge.merged_home(first, "feat", "main", only_default=True, cwd=clone) == "main via MR !7"
    )


def test_without_a_branch_or_a_logged_in_cli(
    clone: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bins = tmp_path / "bins"
    bins.mkdir()
    fake(bins, "gt", "exit 1")
    fake(bins, "gh", "exit 1")
    fake(bins, "glab", "exit 1")
    monkeypatch.setenv("PATH", system_path(bins))
    head = git("rev-parse", "HEAD", cwd=clone)
    assert forge.merged_home(head, None, "main", only_default=False, cwd=clone) is None
    assert forge.merged_home(head, "feat", "main", only_default=False, cwd=clone) is None
    assert [c.split()[0] for c in (bins / "calls").read_text().splitlines()] == ["gt", "gh", "glab"]
