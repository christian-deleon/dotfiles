from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import pytest

from dotcli.core.errors import DotError
from dotcli.recall import export, qmd, repo, talks, tracker
from dotcli.recall.config import Source
from dotcli.recall.entries import Export
from dotcli.recall.tracker import Forge
from tests.recall.conftest import Configure


class Sources:
    """What the tracker holds; the other exporters write one fixed entry each."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.tickets = {"widget#1": "2026-01-01", "widget#2": "2026-01-02"}
        self.failing = False
        self.cached: list[dict[str, object]] = []
        self.steps: list[str] = []
        monkeypatch.setattr(Forge, "of", self._forge)
        monkeypatch.setattr(tracker, "export", self._tracker)
        monkeypatch.setattr(repo, "commits", self._writes("commits/a"))
        monkeypatch.setattr(repo, "files", self._writes("docs/a"))
        monkeypatch.setattr(talks, "export", self._writes("talks/x/000"))
        for step in ("require", "update", "embed"):
            monkeypatch.setattr(qmd, step, self._step(step))

    @staticmethod
    def _forge(checkout: Path) -> Forge:
        return Forge("gt", "git.example.com")

    def _writes(self, path: str) -> Callable[[object, Export], None]:
        def write(_: object, out: Export) -> None:
            self._write(out, path)

        return write

    def _step(self, name: str) -> Callable[..., None]:
        def step(*_: object) -> None:
            self.steps.append(name)

        return step

    @staticmethod
    def _write(out: Export, path: str) -> None:
        out.write(path, {"date": "2026-02-01"}, "t", "About widget#1")

    def _tracker(
        self, on: Forge, name: str, out: Export, cache: dict[str, object]
    ) -> dict[str, object]:
        if self.failing:
            raise DotError("git.example.com: HTTP 502")
        self.cached.append(dict(cache))
        if name != "acme/widget":
            return {}
        for key, day in self.tickets.items():
            number = int(key.partition("#")[2])
            out.tickets[key] = {"date": day, "path": f"tickets/{number:04d}/000.md"}
            self._write(out, f"tickets/{number:04d}/000")
        return {"widget#1": {"updated": "u"}}


@pytest.fixture
def sources(monkeypatch: pytest.MonkeyPatch) -> Sources:
    return Sources(monkeypatch)


@pytest.fixture
def source(configure: Configure) -> Source:
    return configure()


def files(source: Source) -> set[str]:
    return {str(p.relative_to(source.corpus)) for p in source.corpus.rglob("*") if p.is_file()}


def test_refresh_exports_indexes_and_records_the_links(source: Source, sources: Sources) -> None:
    done = export.refresh(source)
    assert (done.added, done.changed, done.removed) == (5, 0, 0)
    assert "tickets/0001/000.md" in files(source)
    links = json.loads(source.links.read_text())
    assert links["entries"]["commits/a.md"] == ["widget#1"]
    newest = links["tickets"]["widget#1"]["mentions"]
    assert {m["path"] for m in newest} >= {"commits/a.md", "talks/x/000.md"}
    assert sources.steps == ["require", "update", "embed"]
    assert export.refreshed(source) is not None
    assert not (source.data / "new").exists()


def test_the_second_refresh_changes_nothing_and_reuses_the_details(
    source: Source, sources: Sources
) -> None:
    export.refresh(source)
    done = export.refresh(source)
    assert (done.added, done.changed, done.removed) == (0, 0, 0)
    assert sources.cached[-1] == {"widget#1": {"updated": "u"}}


def test_a_failed_download_leaves_everything_as_it_was(source: Source, sources: Sources) -> None:
    export.refresh(source)
    before, links = files(source), source.links.read_text()
    sources.failing = True
    with pytest.raises(DotError, match="502"):
        export.refresh(source)
    assert files(source) == before
    assert source.links.read_text() == links


def test_an_export_that_lost_a_whole_kind_is_refused(source: Source, sources: Sources) -> None:
    export.refresh(source)
    before = files(source)
    sources.tickets = {}
    with pytest.raises(DotError, match="tickets"):
        export.refresh(source)
    assert files(source) == before


def test_a_conversation_the_harness_deleted_still_counts_as_a_mention(
    source: Source, sources: Sources, monkeypatch: pytest.MonkeyPatch
) -> None:
    export.refresh(source)
    monkeypatch.setattr(talks, "export", lambda source, out: None)  # type: ignore[misc]
    for _ in range(2):
        export.refresh(source)
        links = json.loads(source.links.read_text())
        assert links["entries"]["talks/x/000.md"] == ["widget#1"]
        mentions = links["tickets"]["widget#1"]["mentions"]
        assert [m["title"] for m in mentions if m["path"] == "talks/x/000.md"] == ["t"]


def test_without_qmd_nothing_is_read(
    source: Source, sources: Sources, monkeypatch: pytest.MonkeyPatch
) -> None:
    def missing() -> str:
        raise DotError("not installed")

    monkeypatch.setattr(qmd, "require", missing)
    with pytest.raises(DotError, match="not installed"):
        export.refresh(source)
    assert not sources.cached


def test_the_export_is_private(source: Source, sources: Sources) -> None:
    export.refresh(source)
    assert source.data.stat().st_mode & 0o077 == 0
    assert (source.corpus / "talks/x/000.md").stat().st_mode & 0o077 == 0
    probe = Path.home() / "after"
    probe.touch()
    assert probe.stat().st_mode & 0o044, "the umask leaked out of refresh"
