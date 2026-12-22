from __future__ import annotations

import json
from pathlib import Path

import pytest

from dotcli.main import cli, run
from dotcli.recall import qmd
from dotcli.recall.config import Source
from tests.git_fixtures import git, make_clone, write_gitconfig
from tests.recall.conftest import Configure

pytestmark = pytest.mark.usefixtures("qmd_folder")

EXISTING = "pub fn cut(s: &str) -> String {\n    s.chars().take(4).collect()\n}\n"


@pytest.fixture
def widget(configure: Configure, monkeypatch: pytest.MonkeyPatch) -> Source:
    """A project whose checkout has one committed Rust file, and an index of it."""
    write_gitconfig(Path.home())
    source = configure("widget")
    source.checkout.rmdir()
    make_clone(source.checkout.parent, "widget")
    commit(source.checkout, "src/text.rs", EXISTING)
    git("push", "-q", "origin", "HEAD", cwd=source.checkout)
    git("switch", "-qc", "feat/x", cwd=source.checkout)
    qmd.update(source)
    monkeypatch.chdir(source.checkout)
    return source


def write(repo: Path, name: str, text: str) -> None:
    file = repo / name
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text)


def commit(repo: Path, name: str, text: str) -> None:
    write(repo, name, text)
    git("add", name, cwd=repo)
    git("commit", "-qm", name, cwd=repo)


def answer(folder: Path, *paths: str) -> None:
    hits = [{"file": f"code/{path}", "title": path, "line": 1} for path in paths]
    (folder / "widget.json").write_text(json.dumps(hits))


def queries(folder: Path) -> list[str]:
    asked = folder / "asked"
    lines = asked.read_text().splitlines() if asked.exists() else []
    return [json.loads(line)["text"] for line in lines]


def similar(capsys: pytest.CaptureFixture[str]) -> str:
    assert run(cli, ["recall", "similar"]) == 0
    return capsys.readouterr().out


def test_new_definitions_are_compared_committed_uncommitted_or_untracked(
    widget: Source, qmd_folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = widget.checkout
    commit(
        repo, "src/a.rs", "/// Shortens.\nfn shorten(\n    s: &str,\n) -> String {\n    x(s)\n}\n"
    )
    write(repo, "src/text.rs", EXISTING + "\nstruct Clip {\n    max: usize,\n}\n")
    write(repo, "scripts/b.py", "def trim(s):\n    s = s.strip()\n    return s[:4]\n\nX = 1\n")
    answer(qmd_folder, "src/text.rs")

    out = similar(capsys)

    asked = queries(qmd_folder)
    assert sorted(asked) == sorted(
        [
            "/// Shortens. fn shorten( s: &str, ) -> String { x(s) }",
            "struct Clip { max: usize, }",
            "def trim(s): s = s.strip() return s[:4]",
        ]
    )
    assert "src/a.rs:2" in out
    assert "src/text.rs:1" in out


def test_changed_moved_and_test_definitions_are_not_new(
    widget: Source, qmd_folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = widget.checkout
    (repo / "src/text.rs").unlink()
    write(repo, "src/moved.rs", EXISTING.replace("s: &str", "s: &str, n: usize"))
    test = "#[cfg(test)]\nmod tests {\n    fn helper() {\n        work()\n    }\n}\n"
    write(repo, "src/c.rs", test)
    write(repo, "tests/d.rs", "fn fixture() {\n    work()\n}\n")

    assert "No new definitions" in similar(capsys)
    assert queries(qmd_folder) == []


def test_only_code_of_the_same_language_outside_tests_is_offered(
    widget: Source, qmd_folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write(widget.checkout, "src/a.rs", "fn shorten(s: &str) -> String {\n    x(s)\n}\n")
    answer(qmd_folder, "deploy/values.yaml", "tests/text.rs", "src/text.rs")

    out = similar(capsys)

    assert "src/text.rs:1" in out
    assert "values.yaml" not in out
    assert "tests/text.rs" not in out
