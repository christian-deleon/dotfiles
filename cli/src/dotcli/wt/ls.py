"""The roster as a table for people."""

from __future__ import annotations

from dotcli.core import ui
from dotcli.wt.roster import Entry

_HEADINGS = [
    "BRANCH",
    "FOLDER",
    "SESSION",
    "TOOL",
    "MODEL",
    "AHEAD",
    "BEHIND",
    "DIRTY",
    "REBASE",
    "CLAIMS",
    "WINDOW",
]


def _count(value: int | None) -> str:
    return "-" if value is None else str(value)


def _row(e: Entry) -> list[str]:
    session = "-"
    if e.session:
        session = e.session.state
        if e.session.state_age is not None:
            session += f" {e.session.state_age // 60}m"
    tool = (e.session.tool if e.session else None) or (e.launch.harness if e.launch else None)
    model = "-"
    if e.launch and (e.launch.model or e.launch.effort):
        model = " ".join(filter(None, [e.launch.model or "default", e.launch.effort]))
    dirty = {None: "?", True: "yes", False: "-"}[e.dirty]
    if e.operation:
        rebase = e.operation
    elif e.rebase_conflicts:
        rebase = "conflicts"
    else:
        rebase = "clean" if (e.behind or 0) > 0 else "-"
    claims = [",".join(e.claims)] if e.claims else []
    if e.queued:
        claims.append("waiting: " + ",".join(e.queued))
    return [
        e.branch or "(no branch)",
        e.name,
        session,
        tool or "-",
        model,
        _count(e.ahead),
        _count(e.behind),
        dirty,
        rebase,
        " ".join(claims) or "-",
        e.session.window if e.session else "-",
    ]


def table(entries: list[Entry]) -> str:
    return ui.table([_HEADINGS, *(_row(e) for e in entries)])


def notes(entries: list[Entry]) -> list[str]:
    """Warnings about commits on no branch, which closing the folder would lose."""
    return [
        f"{e.name} has {e.ahead} commit(s) on no branch; name one there with git switch -c <branch>"
        for e in entries
        if e.detached and (e.ahead or 0) > 0 and e.operation is None
    ]
