from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from dotcli.core.errors import DotError
from dotcli.recall import tracker
from dotcli.recall.entries import Export
from dotcli.recall.tracker import Forge
from tests.engine.fakes import FakeBin


def issue(number: int, **fields: Any) -> dict[str, Any]:
    return {
        "number": number,
        "title": f"ticket {number}",
        "body": "",
        "state": "open",
        "user": {"login": "ann"},
        "created_at": "2026-01-02T03:04:05Z",
        "updated_at": "2026-01-03T03:04:05Z",
        "milestone": None,
        "pull_request": None,
        **fields,
    }


class FakeForge:
    """``gt`` or ``gh`` answering ``api <path>`` from files; a path with no file fails."""

    def __init__(self, bin_: FakeBin, folder: Path, name: str) -> None:
        self.bin, self.folder, self.name = bin_, folder, name
        folder.mkdir(exist_ok=True)
        body = (
            f'for a in "$@"; do case "$a" in repos/*) f="{folder}/$(echo "${{a%%\\?*}}" | tr / _)"'
            ';; esac; done; [ -f "$f" ] || { echo "HTTP 502" >&2; exit 1; }; cat "$f"'
        )
        bin_.add(name, body)

    def reply(self, path: str, *pages: list[Any]) -> None:
        (self.folder / path.replace("/", "_")).write_text(json.dumps(pages))

    def one(self, path: str, items: list[Any]) -> None:
        (self.folder / path.replace("/", "_")).write_text(json.dumps(items))

    def asked(self, part: str) -> int:
        return sum(part in call for call in self.bin.calls())


@pytest.fixture
def fakes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> FakeBin:
    monkeypatch.setattr(tracker, "WAITS", (0, 0))
    return FakeBin(tmp_path, monkeypatch)


@pytest.fixture
def export(tmp_path: Path) -> Export:
    return Export(tmp_path / "new", ("acme/widget", "acme/widget-db"))


def base(fake: FakeForge, repo: str = "acme/widget") -> str:
    path = f"repos/{repo}"
    fake.reply(f"{path}/issues/comments", [])
    fake.reply(f"{path}/milestones", [])
    return path


def test_gitea_tickets_become_dated_entries_with_their_links(
    fakes: FakeBin, export: Export, tmp_path: Path
) -> None:
    fake = FakeForge(fakes, tmp_path / "api", "gt")
    path = base(fake)
    merge = {"merged": True}
    fake.reply(
        f"{path}/issues",
        [issue(1, body="Pump leaks", milestone={"title": "M1"})],
        [issue(2, state="closed", pull_request=merge, body="Closes #1\nsee widget-db#9")],
    )
    comment = {
        "body": "Still leaks",
        "user": {"login": "bob"},
        "created_at": "2026-02-01T00:00:00Z",
    }
    fake.reply(
        f"{path}/issues/comments", [{**comment, "issue_url": "https://x/acme/widget/issues/1"}]
    )
    fake.reply(
        f"{path}/issues/1/dependencies", [{"number": 9, "repository": {"name": "widget-db"}}]
    )
    review = {
        "id": 5,
        "body": "Looks right",
        "state": "APPROVED",
        "submitted_at": "2026-02-03T00:00:00Z",
        "user": {"login": "cat"},
        "comments_count": 1,
    }
    fake.reply(f"{path}/pulls/2/reviews", [review])
    note = {"body": "Why 3?", "path": "a.py", "created_at": "2026-02-02T00:00:00Z", "user": None}
    fake.one(f"{path}/pulls/2/reviews/5/comments", [note])
    fake.reply(
        f"{path}/milestones",
        [
            {
                "id": 7,
                "title": "M1",
                "state": "open",
                "created_at": "2026-01-01T00:00:00Z",
                "description": "First",
            }
        ],
    )

    fresh = tracker.export(Forge("gt", "git.example.com"), "acme/widget", export, {})

    first = export.tickets["widget#1"]
    assert (first["state"], first["milestone"], first["needs"]) == ("open", "M1", ["widget-db#9"])
    second = export.tickets["widget#2"]
    assert (second["kind"], second["state"], second["closes"]) == (
        "merge-request",
        "merged",
        ["widget#1"],
    )
    entry = (export.root / "tickets/0001/001.md").read_text()
    assert 'date: "2026-02-01"' in entry
    assert 'by: "bob"' in entry
    assert "Still leaks" in entry
    # Oldest first: the line comment came before the review.
    assert "review comment on a.py" in (export.root / "tickets/0002/001.md").read_text()
    assert "review (approved)" in (export.root / "tickets/0002/002.md").read_text()
    assert "# Milestone: M1" in (export.root / "tickets/milestone-7/000.md").read_text()
    assert set(fresh) == {"widget#1", "widget#2"}


def test_github_marks_merged_requests_and_reads_line_comments_in_bulk(
    fakes: FakeBin, export: Export, tmp_path: Path
) -> None:
    fake = FakeForge(fakes, tmp_path / "api", "gh")
    path = base(fake)
    merged = {"merged_at": "2026-02-01T00:00:00Z"}
    fake.reply(
        f"{path}/issues",
        [
            issue(3, state="closed", pull_request=merged),
            issue(4, state="closed", pull_request={"merged_at": None}),
            issue(5),
        ],
    )
    fake.reply(f"{path}/pulls/3/reviews", [])
    fake.reply(f"{path}/pulls/4/reviews", [])
    fake.reply(
        f"{path}/issues/5/dependencies/blocked_by",
        [{"number": 8, "repository_url": "https://api.example.com/repos/acme/widget-db"}],
    )
    fake.reply(
        f"{path}/pulls/comments",
        [
            {
                "pull_request_url": "https://api.example.com/repos/acme/widget/pulls/3",
                "path": "b.py",
                "body": "Rename it",
                "created_at": "2026-02-01T00:00:00Z",
                "user": {"login": "bob"},
            }
        ],
    )
    tracker.export(Forge("gh", "github.com"), "acme/widget", export, {})
    assert export.tickets["widget#3"]["state"] == "merged"
    assert export.tickets["widget#4"]["state"] == "closed"
    assert export.tickets["widget#5"]["needs"] == ["widget-db#8"]
    assert "Rename it" in (export.root / "tickets/0003/001.md").read_text()


def test_a_second_repo_gets_its_own_names(fakes: FakeBin, export: Export, tmp_path: Path) -> None:
    fake = FakeForge(fakes, tmp_path / "api", "gt")
    path = base(fake, "acme/widget-db")
    fake.reply(f"{path}/issues", [issue(9, state="closed", body="after #8")])
    tracker.export(Forge("gt", "git.example.com"), "acme/widget-db", export, {})
    text = (export.root / "tickets/widget-db-0009/000.md").read_text()
    assert "# widget-db #9 ticket 9" in text
    assert export.points["tickets/widget-db-0009/000.md"] == ["widget-db#8"]


def test_details_are_read_again_only_for_a_ticket_that_changed(
    fakes: FakeBin, export: Export, tmp_path: Path
) -> None:
    fake = FakeForge(fakes, tmp_path / "api", "gt")
    path = base(fake)
    fake.reply(f"{path}/issues", [issue(1), issue(2, updated_at="2026-05-05T00:00:00Z")])
    fake.reply(f"{path}/issues/2/dependencies", [])
    known = {"updated": "2026-01-03T03:04:05Z", "reviews": [], "needs": ["widget#2"]}
    cache = {"widget#1": known, "widget#2": known}
    tracker.export(Forge("gt", "git.example.com"), "acme/widget", export, cache)
    assert export.tickets["widget#1"]["needs"] == ["widget#2"]
    assert export.tickets["widget#2"]["needs"] == []
    assert fake.asked("issues/1/dependencies") == 0


def test_a_request_that_keeps_failing_stops_the_export(
    fakes: FakeBin, export: Export, tmp_path: Path
) -> None:
    fake = FakeForge(fakes, tmp_path / "api", "gt")
    with pytest.raises(DotError, match=r"acme/widget.*HTTP 502"):
        tracker.export(Forge("gt", "git.example.com"), "acme/widget", export, {})
    assert fake.asked("repos/acme/widget/issues?") == 3
