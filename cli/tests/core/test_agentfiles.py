from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from dotcli.core import agentfiles, paths
from dotcli.core.errors import DotError
from tests.conftest import system_path


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True
    ).stdout


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "agent-files"
    path.mkdir()
    git(path, "init", "-q", "-b", "main")
    git(path, "config", "user.email", "t@example.com")
    git(path, "config", "user.name", "T")
    git(path, "config", "commit.gpgsign", "false")
    monkeypatch.setenv("DOT_AGENT_FILES", str(path))
    return path


def test_an_initialized_checkout_is_ready(repo: Path) -> None:
    assert agentfiles.ensure() == repo


def test_an_explicit_plain_directory_is_used_as_is(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plain = tmp_path / "plain"
    plain.mkdir()
    monkeypatch.setenv("DOT_AGENT_FILES", str(plain))
    assert agentfiles.ensure() == plain


def test_an_explicit_missing_directory_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DOT_AGENT_FILES", str(tmp_path / "nope"))
    with pytest.raises(DotError, match="agent-files not found"):
        agentfiles.ensure()


def test_the_default_location_is_initialized_as_a_submodule(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    production = tmp_path / ".dotfiles"
    production.mkdir()
    (production / ".gitmodules").write_text(
        '[submodule "agent-files"]\n\tpath = agent-files\n\turl = x\n\tbranch = main\n'
    )
    log = tmp_path / "git.log"
    fake = tmp_path / "bin" / "git"
    fake.parent.mkdir()
    fake.write_text(
        f"""#!/bin/bash
printf '%s\\n' "$*" >> {log}
case "$*" in
    *"submodule update --init agent-files") mkdir -p {production}/agent-files/.git ;;
    *"config --file .gitmodules --get submodule.agent-files.branch") echo main ;;
    *"symbolic-ref --short HEAD") exit 1 ;;
esac
"""
    )
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", system_path(fake.parent))
    monkeypatch.delenv("DOT_AGENT_FILES", raising=False)
    monkeypatch.setattr(paths, "PRODUCTION", production)
    assert agentfiles.ensure() == production / "agent-files"
    calls = log.read_text().splitlines()
    assert calls[0] == f"-C {production} submodule update --init agent-files"
    assert calls[-1] == f"-C {production}/agent-files checkout main"


def test_commit_records_changes_under_a_path(repo: Path) -> None:
    (repo / "env/work").mkdir(parents=True)
    (repo / "env/work/AGENTS.md").write_text("x\n")
    (repo / "other.txt").write_text("y\n")
    agentfiles.commit(repo, "env/work", "feat(env/work): scaffold")
    assert git(repo, "log", "--format=%s").strip() == "feat(env/work): scaffold"
    assert git(repo, "status", "--porcelain").strip() == "?? other.txt"
    agentfiles.commit(repo, "env/work", "again")
    assert git(repo, "rev-list", "--count", "HEAD").strip() == "1"


def test_commit_without_git_does_nothing(tmp_path: Path) -> None:
    agentfiles.commit(tmp_path, "env/x", "msg")
