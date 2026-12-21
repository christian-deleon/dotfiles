from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

import pytest

from dotcli.core.errors import DotError
from dotcli.recall import qmd, search
from dotcli.recall.config import Source
from tests.recall.conftest import Configure


@pytest.fixture
def source(configure: Configure) -> Source:
    return configure()


class Index:
    """Stands in for QMD: ``answers`` are the results of each query in turn."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.asked: list[dict[str, Any]] = []
        self.answers: list[list[dict[str, Any]]] = []
        monkeypatch.setattr(qmd, "ask", self._ask)

    def _ask(self, source: Source, query: dict[str, Any]) -> list[dict[str, Any]]:
        self.asked.append(query)
        return self.answers.pop(0) if self.answers else []


@pytest.fixture
def index(monkeypatch: pytest.MonkeyPatch) -> Index:
    return Index(monkeypatch)


def result(path: str, **meta: str) -> dict[str, Any]:
    return {"file": f"qmd://{path}", "title": path, "line": 1, "snippet": "", "metadata": meta}


def ticket(number: int, date: str, **fields: Any) -> dict[str, Any]:
    return {
        "title": f"ticket {number}",
        "kind": "issue",
        "state": "open",
        "date": date,
        "milestone": None,
        "path": f"tickets/{number:04d}/000.md",
        "closes": [],
        "needs": [],
        "mentions": [],
        **fields,
    }


def record(source: Source, tickets: dict[str, Any], entries: dict[str, list[str]]) -> None:
    source.data.mkdir(parents=True)
    source.links.write_text(json.dumps({"tickets": tickets, "entries": entries}))
    for item in tickets.values():
        path = source.corpus / item["path"]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("---\nqmd:\n---\n# t\n\nReplace the `pump_seal` in PumpHouse\n")


@pytest.mark.parametrize(
    ("typed", "sent"),
    [
        ('why "pump" leaks', "why pump leaks"),
        ("run --force -x now", "run force x now"),
        ("line one\nline  two", "line one line two"),
        ("built-in e2e-test", "built-in e2e-test"),
    ],
)
def test_a_question_is_cleaned_of_what_qmd_rejects(typed: str, sent: str) -> None:
    assert search.clean(typed) == sent


def paths(hits: Sequence[search.Hit]) -> list[str]:
    return [h.path for h in hits]


def test_a_long_ticket_takes_one_place(source: Source, index: Index) -> None:
    index.answers = [
        [
            result("tickets/0001/003.md"),
            result("tickets/0001/000.md"),
            result("commits/a.md"),
            result("commits/b.md"),
        ]
    ]
    hits = search.query(source, "pump", limit=2)
    assert paths(hits) == ["tickets/0001/003.md", "commits/a.md"]
    assert "code" not in index.asked[0]["collections"]


def test_filters_are_joined(source: Source, index: Index) -> None:
    rules = [search.rule("state", "eq", "open"), search.rule("date", "gte", "2026-01-01")]
    search.query(source, "pump", kinds=["tickets"], rules=rules)
    assert index.asked[0]["collections"] == ["tickets"]
    assert index.asked[0]["filter"] == {"operator": "and", "operands": rules}


def test_a_brief_groups_links_and_finds_the_later_ticket(source: Source, index: Index) -> None:
    mention = {"path": "talks/claude-x/000.md", "date": "2026-02-09", "title": "chat"}
    own = {"path": "tickets/0002/001.md", "date": "2026-02-08", "title": "itself"}
    tickets = {
        "widget#1": ticket(1, "2026-01-01"),
        "widget#2": ticket(2, "2026-02-01", needs=["widget#1"], mentions=[mention, own]),
        "widget#3": ticket(3, "2026-02-05", needs=["widget#2"]),
        "widget#4": ticket(
            4, "2026-02-06", kind="merge-request", state="merged", closes=["widget#2"]
        ),
        "widget#9": ticket(9, "2026-03-01"),
    }
    record(source, tickets, {"tickets/0002/000.md": ["widget#1", "widget#9", "widget#77"]})
    index.answers = [[result("tickets/0009/002.md", date="2026-03-01")], [], []]

    found = search.brief(source, "#2")

    assert found.key == "widget#2"
    assert found.links == {
        "Waits on": ["widget#1"],
        "Holds up": ["widget#3"],
        "Closed by": ["widget#4"],
        "It mentions": ["widget#9"],
    }
    assert [m["path"] for m in found.mentions] == ["talks/claude-x/000.md"]
    assert paths(found.later) == ["tickets/0009/002.md"]
    later, _, earlier = index.asked
    assert search.rule("date", "gt", "2026-02-01") in later["filter"]["operands"]
    assert earlier["filter"] == search.rule("date", "lte", "2026-02-01")


def test_a_later_ticket_is_found_through_an_entry_that_names_it(
    source: Source, index: Index
) -> None:
    tickets = {
        "widget#1": ticket(1, "2026-01-01"),
        "widget#5": ticket(5, "2026-02-01"),
        "widget#6": ticket(6, "2026-02-02"),
    }
    record(source, tickets, {"tickets/0005/001.md": ["widget#6", "widget#1"]})
    index.answers = [[result("tickets/0005/001.md", date="2026-02-01")]]
    assert paths(search.brief(source, "1").later) == [
        "tickets/0005/001.md",
        "tickets/0006/000.md",
    ]


def test_a_brief_lists_the_open_tickets_of_the_plans_it_runs_into(
    source: Source, index: Index
) -> None:
    def planned(number: int, plan: str, **fields: Any) -> dict[str, Any]:
        return ticket(number, "2026-02-01", milestone=plan, **fields)

    tickets = {
        "widget#1": ticket(1, "2026-01-01", milestone="Own"),
        "widget#2": planned(2, "Own"),
        "widget#5": planned(5, "Rebuild"),
        "widget#6": planned(6, "Rebuild"),
        "widget#7": planned(7, "Rebuild", state="closed"),
        "widget#8": planned(8, "Shipped", state="closed"),
        "widget#9": planned(9, "Shipped"),
        "widget#10": planned(10, "Rebuild", kind="merge-request"),
    }
    record(source, tickets, {})
    found = [result(f"tickets/{n:04d}/000.md") for n in (2, 8, 5)]
    index.answers = [found]
    assert search.brief(source, "1").plans == {"Rebuild": ["widget#5", "widget#6"]}


def test_a_real_hit_in_a_ticket_beats_the_link_that_led_to_it(source: Source, index: Index) -> None:
    tickets = {
        "widget#1": ticket(1, "2026-01-01"),
        "widget#5": ticket(5, "2026-02-01"),
        "widget#6": ticket(6, "2026-02-02"),
    }
    record(source, tickets, {"tickets/0005/001.md": ["widget#6"]})
    index.answers = [[result("tickets/0005/001.md")], [result("tickets/0006/004.md")]]
    assert paths(search.brief(source, "1").later)[0] == "tickets/0006/004.md"


def test_the_second_query_names_the_components_the_ticket_touches(
    source: Source, index: Index
) -> None:
    record(source, {"widget#1": ticket(1, "2026-01-01")}, {})
    search.brief(source, "widget#1")
    text = index.asked[1]["searches"][0]["query"]
    assert text.startswith("replace, delete, move or redesign:")
    assert "pump_seal" in text
    assert "PumpHouse" in text


def test_an_unknown_ticket_and_an_empty_index_say_what_to_run(source: Source, index: Index) -> None:
    with pytest.raises(DotError, match="dot recall refresh"):
        search.brief(source, "1")
    record(source, {"widget#1": ticket(1, "2026-01-01")}, {})
    with pytest.raises(DotError, match="widget#8"):
        search.brief(source, "8")


def test_the_speaker_is_the_last_one_named_before_the_line(source: Source) -> None:
    path = source.corpus / "talks/claude-x/000.md"
    path.parent.mkdir(parents=True)
    path.write_text("---\n---\n# t\n\n**You:** why\n\n**Agent:** because\nof this\n")
    assert search.speaker(source, "talks/claude-x/000.md", 5) == "You"
    assert search.speaker(source, "talks/claude-x/000.md", 8) == "Agent"
    assert search.speaker(source, "talks/claude-x/000.md", 2) == "You"
