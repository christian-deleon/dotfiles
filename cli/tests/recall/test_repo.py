from __future__ import annotations

from pathlib import Path

import pytest

from dotcli.core.errors import DotError
from dotcli.recall import repo
from dotcli.recall.entries import Export
from tests.git_fixtures import git, make_clone, write_gitconfig


@pytest.fixture
def clone(tmp_path: Path) -> Path:
    write_gitconfig(Path.home())
    path = make_clone(tmp_path)
    for name, text in {
        "docs/design/pump.md": "# Pump design\n\nSee #3.\n",
        "docs/schema.sql": "create table t();\n",
        "AGENTS.md": "# Rules\n",
        "src/pump.py": "def pump(): ...\n",
        "justfile": "test:\n",
        ".github/workflows/ci.yml": "on: push\n",
        "Cargo.lock": "x\n",
        "logo.png": "x\n",
        "tests/fixtures/big.yaml": "a: 1\n",
    }.items():
        (path / name).parent.mkdir(parents=True, exist_ok=True)
        (path / name).write_text(text)
    (path / "src/link.py").symlink_to("pump.py")
    git("add", ".", cwd=path)
    git("commit", "-qm", "feat: add the pump", "-m", "Closes #3", cwd=path)
    git("push", "-q", "origin", "main", cwd=path)
    return path


@pytest.fixture
def export(tmp_path: Path) -> Export:
    return Export(tmp_path / "new", ("acme/widget",))


def test_code_and_docs_come_from_origins_default_branch(clone: Path, export: Export) -> None:
    (clone / "src/unpushed.py").write_text("x\n")
    git("add", ".", cwd=clone)
    git("commit", "-qm", "local only", cwd=clone)
    repo.files(clone, export)
    found = {str(p.relative_to(export.root)) for p in export.root.rglob("*") if p.is_file()}
    assert found == {
        "code/src/pump.py",
        "code/justfile",
        "code/docs/schema.sql",
        "code/dot-github/workflows/ci.yml",
        "docs/docs__design__pump.md",
        "docs/AGENTS.md",
    }
    assert "# Pump design" in (export.root / "docs/docs__design__pump.md").read_text()
    assert export.points == {"docs/docs__design__pump.md": ["widget#3"]}


def test_commits_become_entries_but_bare_merges_do_not(clone: Path, export: Export) -> None:
    git("switch", "-qc", "topic", cwd=clone)
    (clone / "src/valve.py").write_text("x\n")
    git("add", ".", cwd=clone)
    git("commit", "-qm", "fix: valve", cwd=clone)
    git("switch", "-q", "main", cwd=clone)
    git("merge", "-q", "--no-ff", "-m", "Merge branch 'topic'", "topic", cwd=clone)
    git("push", "-q", "origin", "main", cwd=clone)
    repo.commits(clone, export)
    texts = [p.read_text() for p in (export.root / "commits").iterdir()]
    assert len(texts) == 3
    pump = next(t for t in texts if "feat: add the pump" in t)
    assert "Closes #3" in pump
    assert "src/pump.py" in pump
    assert not any("Merge branch" in t for t in texts)


def test_a_default_branch_that_is_gone_is_reported(clone: Path, export: Export) -> None:
    git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/renamed", cwd=clone)
    for read in (repo.commits, repo.files):
        with pytest.raises(DotError, match="renamed"):
            read(clone, export)
