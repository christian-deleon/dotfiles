"""A repository's issues, merge requests, comments, reviews and milestones, read through the
forge's own CLI, so its login is the only credential. Gitea and GitHub answer nearly the
same REST paths; ``Forge`` holds where they differ."""

from __future__ import annotations

import json
import re
import subprocess
import time
from collections import defaultdict
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Any, cast

from dotcli.core import proc
from dotcli.core.errors import DotError
from dotcli.recall.entries import Export, short
from dotcli.wt import forge

type Json = dict[str, Any]
type Note = tuple[str, str, str | None, str]
"""When, what it is, who posted it, and the text."""

WAITS = (1, 4)
"""Seconds before each new try of a failed request."""
_TIMEOUT = 120
_CLOSES = re.compile(r"(?i)\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?):?\s+#(\d+)")


@dataclass(frozen=True)
class Forge:
    cli: str
    host: str

    @classmethod
    def of(cls, checkout: Path) -> Forge:
        """The forge ``checkout``'s origin is on."""
        found = forge.origin_host_repo(checkout)
        if found is None:
            raise DotError(f"{checkout} has no origin on a forge")
        cli = forge.cli_for(found[0], checkout)
        if cli not in ("gt", "gh"):
            raise DotError(f"recall reads Gitea (gt) and GitHub (gh); neither serves {found[0]}")
        return cls(cli, found[0])

    @property
    def github(self) -> bool:
        return self.cli == "gh"

    def _ask(self, path: str, *flags: str) -> Any:
        host = "--hostname" if self.github else "--host"
        cmd = [self.cli, "api", host, self.host, path, *flags]
        why = ""
        for wait in (*WAITS, None):
            try:
                done = proc.capture(cmd, check=False, stderr=True, timeout=_TIMEOUT)
                if done.returncode == 0:
                    return json.loads(done.stdout or "[]")
                why = (done.stderr.strip() or done.stdout.strip()).splitlines()[-1:]
            except (subprocess.TimeoutExpired, ValueError) as err:
                why = [str(err)]
            if wait is not None:
                time.sleep(wait)
        raise DotError(f"{self.host}: {path} failed: {' '.join(why)[:200]}")

    def one(self, path: str) -> list[Json]:
        return cast(list[Json], self._ask(path) or [])

    def every(self, path: str) -> list[Json]:
        """Every item of a list, over all its pages."""
        size = "per_page=100" if self.github else "limit=50"
        pages = self._ask(f"{path}{'&' if '?' in path else '?'}{size}", "--paginate", "--slurp")
        return [item for page in cast(list[list[Json] | None], pages) for item in page or []]


def _inner(item: Json, key: str, name: str) -> str | None:
    """``item[key][name]``; None when either is missing or null."""
    inner = cast(Json | None, item.get(key))
    return inner.get(name) if inner else None


def _who(item: Json) -> str | None:
    return _inner(item, "user", "login")


def _reviews(on: Forge, base: str, item: Json) -> list[Note]:
    found: list[Note] = []
    number = item["number"]
    for review in on.every(f"{base}/pulls/{number}/reviews"):
        when = review.get("submitted_at") or item["updated_at"]
        if (review.get("body") or "").strip():
            state = str(review.get("state") or "").lower()
            found.append((when, f"review ({state})", _who(review), review["body"]))
        # GitHub's line comments come in bulk; see ``_line_comments``.
        if review.get("comments_count"):
            path = f"{base}/pulls/{number}/reviews/{review['id']}/comments"
            found += [_line_comment(c) for c in on.one(path)]
    return found


def _line_comment(comment: Json) -> Note:
    what = f"review comment on {comment.get('path')}"
    return comment["created_at"], what, _who(comment), comment.get("body") or ""


def _needs(on: Forge, base: str, item: Json, repo: str) -> list[str]:
    path = f"{base}/issues/{item['number']}/dependencies{'/blocked_by' if on.github else ''}"
    found: list[str] = []
    for other in on.every(path):
        name = _inner(other, "repository", "name") or short(other.get("repository_url") or "")
        found.append(f"{name or repo}#{other['number']}")
    return found


def _details(on: Forge, base: str, repo: str, item: Json, known: Json | None) -> Json:
    """A ticket's reviews and declared blockers, which cost a request each: read again only
    once the ticket was updated, which both forges count a new blocker as."""
    if known and known["updated"] == item["updated_at"]:
        return known
    asked = item.get("pull_request")
    return {
        "updated": item["updated_at"],
        "reviews": _reviews(on, base, item) if asked else [],
        "needs": _needs(on, base, item, repo) if not asked and item["state"] == "open" else [],
    }


def _number(url: str | None) -> int | None:
    found = re.search(r"/(\d+)$", url or "")
    return int(found[1]) if found else None


def _comments(on: Forge, base: str) -> defaultdict[int, list[Note]]:
    notes: defaultdict[int, list[Note]] = defaultdict(list)
    for comment in on.every(f"{base}/issues/comments"):
        number = _number(comment.get("issue_url") or comment.get("pull_request_url"))
        if number and (comment.get("body") or "").strip():
            note = (comment["created_at"], "comment", _who(comment), comment["body"])
            notes[number].append(note)
    if on.github:
        for comment in on.every(f"{base}/pulls/comments"):
            if number := _number(comment.get("pull_request_url")):
                notes[number].append(_line_comment(comment))
    return notes


def export(on: Forge, repo: str, out: Export, cache: Mapping[str, Json]) -> dict[str, Json]:
    """Write ``repo``'s tickets and milestones; the details to pass as ``cache`` next time."""
    base, name = f"repos/{repo}", short(repo)
    prefix = "" if name == out.main else f"{name}-"
    items = on.every(f"{base}/issues?state=all")
    notes = _comments(on, base)
    with ThreadPoolExecutor(4) as pool:
        known = [cache.get(f"{name}#{item['number']}") for item in items]
        details = list(pool.map(partial(_details, on, base, name), items, known))
    for item, detail in zip(items, details, strict=True):
        number, asked = item["number"], item.get("pull_request")
        key, folder = f"{name}#{number}", f"tickets/{prefix}{number:04d}"
        merged = bool(asked and (asked.get("merged") or asked.get("merged_at")))
        kind = "merge-request" if asked else "issue"
        state = "merged" if merged else item["state"]
        milestone = _inner(item, "milestone", "title")
        body = item["body"] or ""
        closes = [f"{name}#{int(n)}" for n in _CLOSES.findall(body)] if asked else []
        out.tickets[key] = {
            "title": item["title"],
            "kind": kind,
            "state": state,
            "date": item["created_at"][:10],
            "created": item["created_at"],
            "milestone": milestone,
            "path": f"{folder}/000.md",
            "closes": list(dict.fromkeys(closes)),
            "needs": detail["needs"],
        }
        meta = {"kind": kind, "ticket": key, "state": state, "milestone": milestone}
        title = f"{'' if name == out.main else f'{name} '}#{number} {item['title']}"
        summary = f"{kind} {state} · milestone: {milestone or 'none'}\n\n{body}"
        first = {**meta, "part": "body", "date": item["created_at"][:10], "by": _who(item)}
        out.write(f"{folder}/000", first, title, summary, name)
        reviews = cast(list[Note], detail["reviews"])
        said = sorted([*notes[number], *reviews], key=lambda n: n[0])
        for index, (when, what, who, text) in enumerate(said, 1):
            part = {**meta, "part": "comment", "date": when[:10], "by": who}
            out.write(f"{folder}/{index:03d}", part, f"{title} — {what}", text, name)
    for plan in on.every(f"{base}/milestones?state=all"):
        meta = {
            "kind": "milestone",
            "part": "body",
            "state": plan["state"],
            "date": plan["created_at"][:10],
        }
        title, text = f"Milestone: {plan['title']}", plan.get("description") or ""
        out.write(f"tickets/{prefix}milestone-{plan['id']}/000", meta, title, text, name)
    return {f"{name}#{i['number']}": d for i, d in zip(items, details, strict=True)}
