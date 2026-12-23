"""Questions asked of a project's index, and the brief of one ticket: what it links to, what
was filed after it and may have changed it, and what came before."""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import Any, Literal, cast

from dotcli.core import jsonfile
from dotcli.core.errors import DotError
from dotcli.recall import qmd
from dotcli.recall.config import Source
from dotcli.recall.entries import short

type Json = dict[str, Any]
type Order = Literal["meaning", "words", "date"]
"""``meaning`` takes every entry, closest first. The other two take only those that contain the
text: by how much they are about it, or newest first with the undated ones, such as docs, on
top."""

HISTORY = tuple(kind for kind in qmd.COLLECTIONS if kind != "code")
"""What a search covers unless told otherwise. Code answers most questions with a file that
merely uses the same words, so it is searched only when asked for."""
_LONGEST = 2000
_QUERY = 1500
_COMPONENTS = 14
_RANK = 60
"""The usual constant of reciprocal rank fusion."""
_POOL = 200
"""How deep both searches are read before their ranks are joined: an entry far down one list
can still come first for being in the other."""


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
    """Milestones with an open ticket among the later ones, looked at twice as deep as
    ``later`` goes, and all their open tickets: the one that undoes this ticket's work may
    share no words with it."""
    earlier: list[Hit]


def rule(name: str, operator: str, value: object) -> Json:
    return {"field": name, "operator": operator, "value": value}


def parent(path: str) -> str:
    """The ticket or conversation an entry is part of; any other file is its own."""
    return path.rpartition("/")[0] if path.startswith(("tickets/", "talks/")) else path


def _anything(hit: Hit) -> bool:
    return True


def query(
    source: Source,
    text: str,
    *,
    kinds: Sequence[str] = HISTORY,
    rules: Sequence[Json] = (),
    limit: int = 8,
    keep: Callable[[Hit], bool] = _anything,
    by: Order = "meaning",
) -> list[Hit]:
    """The best entry of each ticket, conversation or file, ``limit`` of them if there are
    that many. One long ticket can fill the first places, so more entries are asked for than
    wanted, and more again until the list is full."""
    asked: Json = {
        "text": " ".join(text.split())[:_LONGEST],
        "collections": list(kinds),
        "by": by,
    }
    if rules:
        joined = {"operator": "and", "operands": list(rules)}
        asked["filter"] = rules[0] if len(rules) == 1 else joined
    depth = max(40, limit * 5)
    while True:
        items = qmd.ask(source, {**asked, "limit": depth})
        best: dict[str, Hit] = {}
        for item in items:
            hit = Hit(
                item["file"],
                item.get("title") or item["file"],
                item.get("line") or 1,
                item.get("snippet") or "",
                item.get("metadata") or {},
            )
            if keep(hit):
                best.setdefault(parent(hit.path), hit)
        if len(best) >= limit or len(items) < depth:
            return list(best.values())[:limit]
        depth *= 4


def find(
    source: Source,
    text: str,
    *,
    kinds: Sequence[str] = HISTORY,
    rules: Sequence[Json] = (),
    limit: int = 8,
    newest: bool = False,
) -> list[Hit]:
    """What contains ``text`` as well as what resembles it: by meaning alone, "pump seal"
    also finds every other seal, and misses entries that name it in passing.

    With ``newest``, all that contain it come first, by date. Without, the two rankings are
    joined, as the best answer may be an old one."""
    depth = limit if newest else max(limit, _POOL)
    named = query(
        source, text, kinds=kinds, rules=rules, limit=depth, by="date" if newest else "words"
    )
    if newest and len(named) == limit:
        return named
    alike = query(source, text, kinds=kinds, rules=rules, limit=depth)
    found: dict[str, Hit] = {}
    score: defaultdict[str, float] = defaultdict(float)
    for ranked in (named, alike):
        for rank, hit in enumerate(ranked):
            found.setdefault(parent(hit.path), hit)
            score[parent(hit.path)] += 1 / (_RANK + rank)
    homes = list(found) if newest else sorted(found, key=lambda home: -score[home])
    return [found[home] for home in homes[:limit]]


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
    keep: Callable[[Hit], bool],
) -> list[Hit]:
    """Tickets filed after this one, by likeness to its text and to what it calls things.

    A later entry that names another later ticket ("superseded by #12") counts for that one
    too. Its vote is split over all it names, or a plan that lists every ticket would lift
    them all."""
    ticket = tickets[key]
    text = _body(source, ticket)
    rules = [rule("date", "gte", ticket["date"]), rule("kind", "in", ["issue", "milestone"])]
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
            limit=limit,
            keep=keep,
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
                if other["created"] <= ticket["created"]:
                    continue
                home = parent(other["path"])
                score[home] += weight / len(named)
                linked[home] = _bare(name, other)
    found = linked | hits
    return [found[home] for home in sorted(score, key=lambda h: -score[h])]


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
    homes = {parent(t["path"]): t for t in tickets.values()}

    def is_later(hit: Hit) -> bool:
        """Days are all an entry has, and plans are filed many tickets a day: on the ticket's
        own day only a ticket filed after it counts, and none of its own plan."""
        if parent(hit.path) == home:
            return False
        if hit.meta.get("date") != ticket["date"]:
            return True
        other = homes.get(parent(hit.path))
        if other is None or other["created"] <= ticket["created"]:
            return False
        return not ticket["milestone"] or other["milestone"] != ticket["milestone"]

    def is_earlier(hit: Hit) -> bool:
        if parent(hit.path) in (home, *(parent(h.path) for h in later)):
            return False
        other = homes.get(parent(hit.path))
        return other is None or other["created"] <= ticket["created"]

    ranked = _later(source, key, tickets, entries, limit * 2, is_later)
    later = ranked[:limit]
    earlier = query(
        source,
        _body(source, ticket)[:_QUERY],
        rules=[rule("date", "lte", ticket["date"])],
        limit=max(4, limit // 2),
        keep=is_earlier,
    )
    return Brief(
        key=key,
        ticket=ticket,
        tickets=tickets,
        links={heading: keys for heading, keys in links.items() if keys},
        mentions=list(mentions.values())[:limit],
        later=later,
        plans=_plans(ticket, tickets, ranked[: limit * 2]),
        earlier=earlier,
    )
