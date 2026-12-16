"""Claims on a project's shared resources: one JSON ledger per project, changed only under
a lock file that is never replaced.

A claim belongs to a worktree path, not to a branch (HEAD is detached mid-rebase) or a
process, so it survives restarts. Requests queue in order; the grant pass hands a waiter
what it still needs once all of it is free and no earlier live waiter reserved any of it.
"""

from __future__ import annotations

import copy
import json
import re
import time
from collections.abc import Callable, Generator, Sequence
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from dotcli.core import fs, git, lock, proc, ui
from dotcli.core.errors import DotError
from dotcli.projects.project import Project

type Ledger = dict[str, Any]
type Record = dict[str, Any]

LOCK_TIMEOUT = 5.0
_LOG_KEEP = 50
_PASS_EVERY = 20
_POLL = 2
_SHARED = re.compile(r"^[ \t\n\v\f\r]*-[ \t\n\v\f\r]*Shared resources:")
_NAME = re.compile(r"[A-Za-z0-9._/@:+-]+")
_SPACE = " \t\n\v\f\r"


def _now() -> int:
    return int(time.time())


def _empty() -> Ledger:
    return {"holders": {}, "queue": [], "seq": 0, "log": []}


def _holders(st: Ledger) -> dict[str, Record]:
    return cast(dict[str, Record], st.get("holders") or {})


def _queue(st: Ledger) -> list[Record]:
    return cast(list[Record], st.get("queue") or [])


@dataclass(frozen=True)
class Grant:
    branch: str
    wt: str
    res: list[str]


def grant_pass(
    st: Ledger, *, exist: Sequence[str], live: Sequence[str], now: int
) -> tuple[Ledger, list[Grant]]:
    """Drop entries of removed worktrees, then walk the queue in order.

    A waiter is granted when what it still needs is free and no earlier live waiter asked
    for any of it, so a multi-resource request cannot starve. The exception: an earlier
    waiter that wants something this waiter holds cannot proceed before this one frees it,
    so its reservation is not honoured (both would deadlock). Waiters without a live
    session keep their place but are skipped and reserve nothing; a request whose every
    resource is already held by its worktree leaves the queue.
    """
    holders = {r: h for r, h in _holders(st).items() if h["wt"] in exist}
    queue: list[Record] = []
    blocked: list[tuple[str, list[str]]] = []
    grants: list[Grant] = []
    for entry in (e for e in _queue(st) if e["wt"] in exist):
        mine = [r for r, h in holders.items() if h["wt"] == entry["wt"]]
        need = [r for r in entry["res"] if r not in mine]
        if not need:
            continue
        if entry["wt"] not in live:
            queue.append(entry)
            continue
        free = all(holders.get(r) is None for r in need)
        unreserved = all(
            any(r in mine for r in res)
            for wt, res in blocked
            if wt != entry["wt"] and any(r in need for r in res)
        )
        if free and unreserved:
            for r in need:
                holders[r] = {
                    "wt": entry["wt"],
                    "branch": entry["branch"],
                    "since": now,
                    "note": entry["note"],
                    "granted_at": now,
                    "acked_at": None,
                }
            grants.append(Grant(entry["branch"], entry["wt"], need))
        else:
            queue.append(entry)
            blocked.append((entry["wt"], entry["res"]))
    return {**st, "holders": holders, "queue": queue}, grants


def granted_lines(grants: Sequence[Grant], labels: dict[str, str]) -> list[str]:
    return [
        f"granted {','.join(g.res)} to {labels.get(g.wt) or g.branch} — tell that session "
        "it is its turn"
        for g in grants
    ]


class Claims:
    """The project's ledger: ``<git common dir>/orchestrate/claims/state.json``."""

    def __init__(self, project: Project) -> None:
        self.project = project

    @property
    def _dir(self) -> Path:
        found = self.project.state_dir() / "claims"
        found.mkdir(parents=True, exist_ok=True)
        return found

    def read(self) -> Ledger:
        return read(self.project)

    def _write(self, st: Ledger) -> None:
        fs.atomic_write(
            self._dir / "state.json",
            json.dumps(st, ensure_ascii=False, separators=(",", ":")) + "\n",
        )

    @contextmanager
    def _locked(self) -> Generator[None]:
        with lock.held(self._dir / "lock", timeout=LOCK_TIMEOUT):
            yield

    def _existing(self) -> list[str]:
        """Paths of the worktrees that still exist, read inside the lock so one created a
        moment ago keeps its claim. An empty listing would read as "every worktree is
        gone", so it fails instead."""
        paths = [str(fs.canonical(w.path)) for w in git.worktrees(self.project.here)]
        if not paths:
            raise DotError("cannot list worktrees; claims left unchanged")
        return paths

    def take(
        self, wt: str, label: str, note: str, names: Sequence[str], *, live: Sequence[str]
    ) -> tuple[list[str], int]:
        """Take every name, or queue for what is not free; exit 2 when queued."""
        with self._locked():
            exist = self._existing()
            now = _now()
            st = self.read()
            have = [r for r, h in _holders(st).items() if h["wt"] == wt]
            have += [r for e in _queue(st) if e["wt"] == wt for r in e["res"]]
            new = [r for r in sorted(set(names)) if r not in have]
            if new:
                st["seq"] = (st.get("seq") or 0) + 1
                request = {
                    "id": st["seq"],
                    "wt": wt,
                    "branch": label,
                    "res": new,
                    "note": note,
                    "at": now,
                }
                st["queue"] = [*_queue(st), request]
            st, grants = grant_pass(st, exist=exist, live=live, now=now)
            for holder in _holders(st).values():
                if (
                    holder["wt"] == wt
                    and holder.get("acked_at") is None
                    and holder.get("granted_at") == now
                ):
                    holder["acked_at"] = now
            self._write(st)
        mine = [r for r, h in _holders(st).items() if h["wt"] == wt]
        waiting = [e["wt"] for e in st["queue"] if e["wt"] in live]
        held = all(r in mine for r in names)
        if held:
            line = f"held: {','.join(names)}"
        else:
            position = waiting.index(wt) if wt in waiting else 0
            line = f"queued at position {position + 1} for {','.join(names)}"
            if mine:
                line += (
                    f"\nnote: still holding {','.join(mine)} while waiting; a session waiting "
                    "for those cannot proceed, so free what you can or take everything in one call"
                )
        others = [g for g in grants if g.wt != wt]
        return [line, *granted_lines(others, {})], 0 if held else 2

    def free(
        self,
        wt: str,
        label: str,
        names: Sequence[str],
        *,
        all: bool = False,
        force: bool = False,
        live: Sequence[str],
        labels: dict[str, str],
    ) -> list[str]:
        """Free names (or all this worktree holds and waits for) and hand them over."""
        with self._locked():
            exist = self._existing()
            now = _now()
            st = self.read()
            holders = _holders(st)
            targets = [r for r, h in holders.items() if h["wt"] == wt] if all else list(names)
            others = [r for r in targets if holders.get(r) and holders[r]["wt"] != wt]
            if others and not force:
                raise DotError(
                    f"claim free: held by another worktree: {','.join(others)} (use --force)"
                )
            forced = [
                {"at": now, "forced_by": label, "res": r, "from": holders[r]["branch"]}
                for r in others
            ]
            st["log"] = [*(st.get("log") or []), *forced][-_LOG_KEEP:]
            freed = [r for r in targets if r in holders]
            st["holders"] = {r: h for r, h in holders.items() if r not in targets}
            dropped: list[str] = []
            if all:
                queue = _queue(st)
                dropped = [r for e in queue if e["wt"] == wt for r in e["res"]]
                st["queue"] = [e for e in queue if e["wt"] != wt]
            st, grants = grant_pass(st, exist=exist, live=live, now=now)
            self._write(st)
        lines = [f"freed: {','.join(freed)}"] if freed else []
        if dropped:
            lines.append(f"no longer waiting for {','.join(dropped)}")
        return (lines or ["nothing to free"]) + granted_lines(grants, labels)

    def gc(self, *, live: Sequence[str], labels: dict[str, str]) -> list[str]:
        """Drop claims of removed worktrees, then hand over."""
        with self._locked():
            exist = self._existing()
            st, grants = grant_pass(self.read(), exist=exist, live=live, now=_now())
            self._write(st)
        return granted_lines(grants, labels)

    def bump(self, wt: str, name: str, *, live: Sequence[str], labels: dict[str, str]) -> list[str]:
        """Move the waiting requests of worktree ``wt`` (named ``name``) to the front."""
        with self._locked():
            exist = self._existing()
            st = self.read()
            queue = _queue(st)
            if not any(e["wt"] == wt for e in queue):
                raise DotError(f"claim bump: {name} is not waiting for anything")
            st["queue"] = [e for e in queue if e["wt"] == wt] + [e for e in queue if e["wt"] != wt]
            st, grants = grant_pass(st, exist=exist, live=live, now=_now())
            self._write(st)
        return granted_lines(grants, labels)

    def _ack(self, wt: str) -> None:
        """Mark grants to ``wt`` as seen; best effort."""
        with suppress(DotError), self._locked():
            now = _now()
            st = self.read()
            for holder in _holders(st).values():
                if holder["wt"] == wt and holder.get("acked_at") is None:
                    holder["acked_at"] = now
            self._write(st)

    def check(self, wt: str, names: Sequence[str], labels: dict[str, str]) -> list[str]:
        """Why ``wt`` does not hold every name; nothing (and its grants acknowledged) when
        it does."""
        holders = _holders(self.read())
        if all((holders.get(r) or {}).get("wt") == wt for r in names):
            self._ack(wt)
            return []
        problems: list[str] = []
        for r in names:
            holder = holders.get(r)
            if holder is None:
                problems.append(f"{r}: free (take it first)")
            elif holder["wt"] != wt:
                problems.append(f"{r}: held by {labels.get(holder['wt']) or holder['branch']}")
        return problems

    def wait(self, wt: str, timeout: int, live: Callable[[str], list[str]]) -> int:
        """Wait up to ``timeout`` seconds for this worktree's queued requests: 0 granted,
        1 not waiting, 2 still waiting.

        Runs the grant pass on its own behalf too, since everyone else's pass skips a
        waiter with no agent session: whenever the ledger changed, and every 20 seconds for
        sessions that ended or worktrees that were removed meanwhile.
        """
        st = self.read()
        waiting = [
            f"waiting #{i} for {','.join(e['res'])}"
            for i, e in enumerate(_queue(st), 1)
            if e["wt"] == wt
        ]
        if not waiting:
            ui.out("not waiting for anything")
            return 1
        ui.out("\n".join(waiting))
        deadline = time.monotonic() + timeout
        seen: Ledger | None = None
        next_pass = 0.0
        while time.monotonic() < deadline:
            if not any(e["wt"] == wt for e in _queue(st)):
                self._ack(wt)
                ui.out("granted")
                return 0
            if st != seen or time.monotonic() >= next_pass:
                with suppress(DotError):
                    self.gc(live=live(wt), labels={})
                seen = self.read()
                next_pass = time.monotonic() + _PASS_EVERY
                if seen != st:
                    st = seen
                    continue
            time.sleep(_POLL)
            st = self.read()
        ui.out("still waiting")
        return 2

    def status(self, labels: dict[str, str]) -> str:
        st = self.read()
        rows: list[list[str]] = []
        holders = _holders(st)
        if not holders:
            rows.append(["no claims held", "", "", ""])
        for r, h in holders.items():
            seen = "granted, not yet acknowledged" if h.get("acked_at") is None else "in use"
            rows.append(
                [r, f"held by {labels.get(h['wt']) or h['branch']}", seen, h.get("note") or ""]
            )
        for i, e in enumerate(_queue(st), 1):
            rows.append(
                [
                    ",".join(e["res"]),
                    f"waiting #{i}: {labels.get(e['wt']) or e['branch']}",
                    "queued",
                    e.get("note") or "",
                ]
            )
        return ui.table(rows)


def read(project: Project) -> Ledger:
    """The ledger as stored; an empty one when there is none."""
    file = project.state_dir() / "claims/state.json"
    try:
        text = file.read_text()
    except FileNotFoundError:
        return _empty()
    if not text.strip():
        return _empty()
    try:
        data: object = json.loads(text)
    except ValueError as err:
        raise DotError(f"{file} is not valid JSON ({err}); claims left unchanged") from None
    if not isinstance(data, dict) or "holders" not in data or "queue" not in data:
        raise DotError(f"{file} is not a claims ledger; claims left unchanged")
    return copy.deepcopy(cast(Ledger, data))


def _profile_text(project: Project) -> str | None:
    """The profile, read from the default branch when it is tracked there: the ledger is
    project-wide, so every worktree must see one list, whatever it has checked out."""
    branch = project.default_branch()
    spec = f"refs/heads/{branch}:.agents/profile.md"
    env = git.safe_env()
    if branch and proc.ok(["git", "cat-file", "-e", spec], cwd=project.here, env=env):
        shown = proc.capture(
            ["git", "show", "--no-textconv", spec],
            cwd=project.here,
            env=env,
            check=False,
            stderr=True,
            errors="replace",
        )
        if shown.returncode == 0:
            return shown.stdout
    found = project.profile()
    if found is None:
        return None
    try:
        return found[0].read_bytes().decode(errors="replace")
    except OSError:
        return None


def names(project: Project) -> list[str]:
    """The resource names of the profile's ``- Shared resources: a, b; gate: …`` line.

    Text after the first ``;`` is the gate. ``none`` and prose such as ``deploy/<service>``
    are no names; the prose is reported so a placeholder line cannot pass for a list.
    """
    text = _profile_text(project) or ""
    for line in text.split("\n"):
        if not _SHARED.match(line):
            continue
        listed = line.partition(":")[2].partition(";")[0].replace("`", "")
        found: set[str] = set()
        for name in (part.strip(_SPACE) for part in listed.split(",")):
            if name in ("", "none"):
                continue
            if not _NAME.fullmatch(name):
                ui.warn(f'profile: "{name}" in Shared resources is not a resource name; ignored')
                continue
            found.add(name)
        return sorted(found)
    return []


def check_registry(project: Project, wanted: Sequence[str]) -> None:
    """Refuse names the profile does not list; any name goes when it lists none."""
    known = names(project)
    if not known:
        return
    for name in wanted:
        if name not in known:
            raise DotError(
                f"claim: unknown resource '{name}' (known: {' '.join(known)}); add it to the "
                "profile's Shared resources line"
            )
