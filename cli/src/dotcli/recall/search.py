"""Questions asked of a project's index, and the brief of one ticket: what it links to, what
was filed after it and may have changed it, and what came before."""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass
from typing import Any, cast

from dotcli.core import jsonfile
from dotcli.core.errors import DotError
from dotcli.recall import qmd
from dotcli.recall.config import Source
from dotcli.recall.entries import short

type Json = dict[str, Any]

HISTORY = tuple(kind for kind in qmd.COLLECTIONS if kind != "code")
"""What a search covers unless told otherwise. Code answers most questions with a file that
merely uses the same words, so it is searched only when asked for."""
_QUERY = 1500
_COMPONENTS = 14
_RANK = 60
"""The usual constant of reciprocal rank fusion."""


@dataclass(frozen=True)
class Hit:
    path: str
    title: str
    line: int
    snippet: str
    meta: Json

    @property
    def kind(self) -> str:
        return self.path.partition("/")[0]


@dataclass(frozen=True)
class Brief:
    key: str
    ticket: Json
    tickets: dict[str, Json]
    links: dict[str, list[str]]
    mentions: list[Json]
    later: list[Hit]
    plans: dict[str, list[str]]
    """Milestones with an open ticket in ``later``, and all their open tickets: the one that
    undoes this ticket's work may share no words with it."""
    earlier: list[Hit]


def clean(text: str) -> str:
    """A question QMD accepts: it rejects unpaired quotes, new lines and words with a
    leading dash, which it reads as its own syntax."""
    return re.sub(r"\s+", " ", re.sub(r'"|(?:(?<=\s)|^)-+(?=\S)', " ", text)).strip()[:2000]


def rule(name: str, operator: str, value: object) -> Json:
    return {"field": name, "operator": operator, "value": value}


def parent(path: str) -> str:
    """The ticket or conversation an entry is part of; any other file is its own."""
    return path.rpartition("/")[0] if path.startswith(("tickets/", "talks/")) else path


def query(
    source: Source,
    text: str,
    *,
    kinds: Sequence[str] = HISTORY,
    rules: Sequence[Json] = (),
    limit: int = 8,
    skip: Collection[str] = (),
) -> list[Hit]:
    """The best entry of each ticket, conversation or file. More are asked for than wanted:
    one long ticket can fill the first places."""
    asked: Json = {
        "searches": [{"type": "vec", "query": clean(text)}],
        "limit": max(40, limit * 5),
        "rerank": False,
        "collections": list(kinds),
    }
    if rules:
        joined = {"operator": "and", "operands": list(rules)}
        asked["filter"] = rules[0] if len(rules) == 1 else joined
    seen = set(skip)
    hits: list[Hit] = []
    for item in qmd.ask(source, asked):
        path = str(item["file"]).removeprefix("qmd://")
        if parent(path) in seen:
            continue
        seen.add(parent(path))
        hits.append(
            Hit(
                path,
                item.get("title") or path,
                item.get("line") or 1,
                item.get("snippet") or "",
                item.get("metadata") or {},
            )
        )
    return hits[:limit]


def speaker(source: Source, path: str, line: int) -> str | None:
    """Who is speaking at ``line`` of a conversation: the first speaker when it is above
    them all."""
    who = None
    try:
        text = (source.corpus / path).read_text(errors="replace")
    except OSError:
        return None
    for number, content in enumerate(text.splitlines(), 1):
        if number > line and who:
            break
        if found := re.match(r"\*\*(You|Agent|Automated|Summary):\*\*", content):
            who = found[1]
    return who


def _body(source: Source, ticket: Json) -> str:
    text = (source.corpus / ticket["path"]).read_text()
    return text.partition("\n---\n")[2]


def _components(text: str) -> list[str]:
    """What a ticket calls things by: words in backquotes and CamelCase names."""
    found = re.findall(r"`([^`\s]{4,60})`|\b([A-Z][a-z]+[A-Z]\w+)\b", text)
    return list(dict.fromkeys(quoted or camel for quoted, camel in found))[:_COMPONENTS]


def _later(
    source: Source,
    key: str,
    tickets: dict[str, Json],
    entries: dict[str, list[str]],
    limit: int,
) -> list[Hit]:
    """Tickets filed after this one, by likeness to its text and to what it calls things.

    A later entry that names another later ticket ("superseded by #12") counts for that one
    too. Its vote is split over all it names, or a plan that lists every ticket would lift
    them all."""
    ticket = tickets[key]
    text = _body(source, ticket)
    rules = [rule("date", "gt", ticket["date"]), rule("kind", "in", ["issue", "milestone"])]
    score: defaultdict[str, float] = defaultdict(float)
    hits: dict[str, Hit] = {}
    linked: dict[str, Hit] = {}
    names = ", ".join(_components(text))
    for asked in (text[:_QUERY], f"replace, delete, move or redesign: {names}"):
        ranked = query(
            source,
            asked,
            kinds=["tickets"],
            rules=rules,
            limit=20,
            skip=[parent(ticket["path"])],
        )
        for rank, hit in enumerate(ranked):
            weight = 1 / (_RANK + rank)
            score[parent(hit.path)] += weight
            hits.setdefault(parent(hit.path), hit)
            named = entries.get(hit.path, [])
            for name in named:
                other = tickets.get(name)
                if not other or name == key or other["kind"] != "issue":
                    continue
                if other["date"] <= ticket["date"]:
                    continue
                home = parent(other["path"])
                score[home] += weight / len(named)
                linked[home] = _bare(name, other)
    found = linked | hits
    return [found[home] for home in sorted(score, key=lambda h: -score[h])][:limit]


def _plans(ticket: Json, tickets: dict[str, Json], later: list[Hit]) -> dict[str, list[str]]:
    by_home = {parent(t["path"]): t for t in tickets.values()}
    plans: dict[str, list[str]] = {}
    for hit in later:
        found = by_home.get(parent(hit.path))
        if not found or found["state"] != "open":
            continue
        plan = found["milestone"]
        if plan and plan != ticket["milestone"] and plan not in plans:
            plans[plan] = [
                key
                for key, other in tickets.items()
                if (other["milestone"], other["state"], other["kind"]) == (plan, "open", "issue")
            ]
    return plans


def _bare(key: str, ticket: Json) -> Hit:
    """A ticket reached only through a link, as if its first entry had been found."""
    meta = {k: ticket[k] for k in ("kind", "state", "date", "milestone")}
    return Hit(ticket["path"], f"{key} {ticket['title']}", 1, "", {**meta, "part": "body"})


def _once(keys: Iterable[str], shown: set[str]) -> list[str]:
    fresh = [k for k in dict.fromkeys(keys) if k not in shown]
    shown.update(fresh)
    return fresh


def brief(source: Source, number: str, *, limit: int = 8) -> Brief:
    """Everything known around the ticket ``12``, ``#12`` or ``widget-db#12``."""
    record = jsonfile.load_object(source.links)
    if record is None:
        raise DotError(f"nothing is indexed for {source.name} yet (dot recall refresh)")
    tickets = cast(dict[str, Json], record["tickets"])
    entries = cast(dict[str, list[str]], record["entries"])
    number = number.removeprefix("#")
    key = number if "#" in number else f"{short(source.repos[0])}#{number}"
    ticket = tickets.get(key)
    if ticket is None:
        raise DotError(f"{key} is not in the index; if it is new, run dot recall refresh")

    shown = {key}
    links = {
        "Waits on": _once(ticket["needs"], shown),
        "Holds up": _once((k for k, t in tickets.items() if key in t["needs"]), shown),
        "Closes": _once(ticket["closes"], shown),
        "Closed by": _once((k for k, t in tickets.items() if key in t["closes"]), shown),
        "It mentions": _once((k for k in entries.get(ticket["path"], []) if k in tickets), shown),
    }
    home = parent(ticket["path"])
    mentions: dict[str, Json] = {}
    for mention in cast(list[Json], ticket["mentions"]):
        if parent(mention["path"]) != home:
            mentions.setdefault(parent(mention["path"]), mention)
    later = _later(source, key, tickets, entries, limit)
    earlier = query(
        source,
        _body(source, ticket)[:_QUERY],
        rules=[rule("date", "lte", ticket["date"])],
        limit=max(4, limit // 2),
        skip=[home, *(parent(h.path) for h in later)],
    )
    return Brief(
        key=key,
        ticket=ticket,
        tickets=tickets,
        links={heading: keys for heading, keys in links.items() if keys},
        mentions=list(mentions.values())[:limit],
        later=later,
        plans=_plans(ticket, tickets, later),
        earlier=earlier,
    )
