"""Bring a project's export and index up to date.

The export is written beside the live one and only its differences are moved over once every
source was read, so a refresh that fails leaves the last good one in place."""

from __future__ import annotations

import json
import os
import shutil
import time
from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Any

from dotcli.core import fs, jsonfile, lock
from dotcli.core.errors import DotError
from dotcli.recall import qmd, repo, talks, tracker
from dotcli.recall.config import Source
from dotcli.recall.entries import Export, merge

_IDLE = 1800
"""Seconds without a search after which a refresh stops the server."""


@dataclass(frozen=True)
class Done:
    added: int
    changed: int
    removed: int
    seconds: float


@contextmanager
def _private_files() -> Generator[None]:
    before = os.umask(0o077)
    try:
        yield
    finally:
        os.umask(before)


def _stamp(source: Source) -> Path:
    return source.data / "refreshed"


def refreshed(source: Source) -> float | None:
    """When the last complete refresh ended; None before the first."""
    try:
        return _stamp(source).stat().st_mtime
    except FileNotFoundError:
        return None


def _read(source: Source, out: Export, known: dict[str, Any]) -> dict[str, Any]:
    """Write every source into ``out``; the ticket details to keep for next time."""
    on = tracker.Forge.of(source.checkout)
    fresh: dict[str, Any] = {}
    with ThreadPoolExecutor(6) as pool:
        trackers = [pool.submit(tracker.export, on, name, out, known) for name in source.repos]
        rest = [
            pool.submit(partial(repo.commits, source.checkout, out)),
            pool.submit(partial(repo.files, source.checkout, out)),
            pool.submit(partial(talks.export, source, out)),
        ]
        for job in trackers:
            fresh |= job.result()
        for job in rest:
            job.result()
    return fresh


def _refuse_a_lost_kind(source: Source, out: Export) -> None:
    """A source that answers with nothing where it had something is broken, not empty."""
    for kind in ("tickets", "commits", "docs", "code"):
        if not out.counts[kind] and any((source.corpus / kind).glob("*")):
            raise DotError(f"{source.name}: the export has no {kind} any more; kept the last one")


def _write_json(path: Path, value: object) -> None:
    fs.atomic_write(path, json.dumps(value, ensure_ascii=False), mode=0o600)


def refresh(source: Source) -> Done:
    began = time.monotonic()
    with _private_files():
        source.corpus.mkdir(parents=True, exist_ok=True)
        with lock.held(source.data / "refresh.lock"):
            new, details = source.data / "new", source.data / "details.json"
            shutil.rmtree(new, ignore_errors=True)
            new.mkdir()
            out = Export(new, source.repos)
            fresh = _read(source, out, jsonfile.load_object(details) or {})
            _refuse_a_lost_kind(source, out)
            for key, ticket in out.tickets.items():
                named = sorted(out.seen[key], key=lambda m: (m["date"] or "", m["path"]))
                ticket["mentions"] = named[::-1]
            added, changed, removed = merge(new, source.corpus)
            shutil.rmtree(new)
            _write_json(source.links, {"tickets": out.tickets, "entries": out.points})
            _write_json(details, fresh)
            qmd.update(source)
            qmd.embed(source)
            _stamp(source).touch()
            qmd.stop_idle(source, _IDLE)
    return Done(added, changed, removed, time.monotonic() - began)


def counts(source: Source) -> dict[str, int]:
    """How many tickets, conversations and files of each kind are indexed."""
    return {
        kind: (
            sum(1 for _ in folder.iterdir())
            if kind != "code"
            else sum(1 for p in folder.rglob("*") if p.is_file())
        )
        for kind in qmd.COLLECTIONS
        if (folder := source.corpus / kind).is_dir()
    }
