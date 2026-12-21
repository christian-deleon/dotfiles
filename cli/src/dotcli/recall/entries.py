"""The export's files: one Markdown entry per comment, review, commit or exchange, whose
front matter holds the fields searches filter on or show. The front matter is embedded with
the text, so a field nobody uses only blurs the match."""

from __future__ import annotations

import json
import re
import threading
from collections import Counter, defaultdict
from collections.abc import Mapping
from pathlib import Path
from typing import Any

SECRET = re.compile(
    r"(?is)("
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----"
    r"|\bAKIA[0-9A-Z]{16}\b"
    r"|\bgh[pousr]_[A-Za-z0-9]{30,}"
    r"|\bglpat-[\w-]{15,}"
    r"|\bnpm_\w{30,}"
    r"|\bhf_\w{30,}"
    r"|\bsk-[A-Za-z0-9_-]{20,}"
    r"|\bxox[abp]-[\w-]{10,}"
    r"|\beyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]{10,}"
    r"|\bops_[\w-]{20,}"
    r"|\bbearer\s+[\w.-]{24,}"
    r"|(?<=://)[^/\s:@<$]+:[^@\s/<$]{6,}(?=@)"
    r"|(?:password|passwd|secret|token|api[_-]?key)[\"']?\s*[:=]\s*[\"']?[^\s\"'`,;]{8,}"
    r")"
)
REDACTED = "[REDACTED]"


def short(repo: str) -> str:
    """``widget`` for ``acme/widget``: how tickets are written, as in ``widget#12``."""
    return repo.rpartition("/")[2]


class Export:
    """Writes entries under ``root`` and records which tickets each one points at.
    Trackers and commits write from several threads."""

    def __init__(self, root: Path, repos: tuple[str, ...]) -> None:
        self.root = root
        self.main = short(repos[0])
        self.counts: Counter[str] = Counter()
        self.tickets: dict[str, dict[str, Any]] = {}
        self.points: dict[str, list[str]] = {}
        """Entry path to the tickets it names."""
        self.seen: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)
        """Ticket to the entries that name it."""
        self._lock = threading.Lock()
        # Longest first, so widget-db#7 is never read as widget.
        names = "|".join(re.escape(short(r)) for r in sorted(repos, key=len, reverse=True))
        full = "|".join(re.escape(r) for r in sorted(repos, key=len, reverse=True))
        owners = "|".join(re.escape(r.partition("/")[0]) for r in repos)
        self._url = re.compile(rf"(?:{full})/(?:issues|pulls?)/\d+")
        self._number = re.compile(rf"(?<![\w&/#])(?:(?:{owners})/)?({names})?#(\d{{1,5}})\b")

    def refs(self, text: str, repo: str) -> list[str]:
        """The tickets ``text`` names, in order; a bare ``#12`` is ``repo``'s."""
        found: list[str] = []
        for url in self._url.findall(text):
            _, name, _, number = url.split("/")
            found.append(f"{name}#{int(number)}")
        for name, number in self._number.findall(text):
            found.append(f"{name or repo}#{int(number)}")
        return list(dict.fromkeys(found))

    def write(
        self,
        path: str,
        meta: Mapping[str, str | None],
        title: str,
        body: str,
        repo: str | None = None,
    ) -> None:
        body, redacted = SECRET.subn(REDACTED, body)
        title = SECRET.sub(REDACTED, re.sub(r"\s+", " ", title)).strip()
        name = f"{path}.md"
        links = [r for r in self.refs(body, repo or self.main) if r != meta.get("ticket")]
        fields = "\n".join(f"    {k}: {json.dumps(v)}" for k, v in meta.items() if v)
        file = self.root / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(f"---\nqmd:\n  metadata:\n{fields}\n---\n# {title}\n\n{body}\n")
        with self._lock:
            self.counts[path.partition("/")[0]] += 1
            self.counts["redacted"] += redacted
            if links:
                self.points[name] = links
            for ticket in links:
                self.seen[ticket].append(
                    {"path": name, "date": meta.get("date"), "title": title[:140]}
                )


def _files(root: Path) -> set[str]:
    return {str(p.relative_to(root)) for p in root.rglob("*") if p.is_file()}


def merge(new: Path, live: Path) -> tuple[int, int, int]:
    """Move what differs in ``new`` into ``live`` and delete what is gone from it; the
    numbers added, changed and removed. A conversation ``new`` has nothing of stays: its
    harness deleted the transcript."""
    fresh, old = _files(new), _files(live)
    held = {p.rpartition("/")[0] for p in fresh if p.startswith("talks/")}
    added = changed = removed = 0
    for path in fresh:
        source, dest = new / path, live / path
        if path in old:
            if source.read_bytes() == dest.read_bytes():
                continue
            changed += 1
        else:
            added += 1
            dest.parent.mkdir(parents=True, exist_ok=True)
        source.replace(dest)
    for path in old - fresh:
        if path.startswith("talks/") and path.rpartition("/")[0] not in held:
            continue
        (live / path).unlink()
        removed += 1
    return added, changed, removed
