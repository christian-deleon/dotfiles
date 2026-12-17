"""What a run changed on disk and how long each phase took, for the summary that
`dot self update`, `install` and `profile use` print."""

from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, cast

CHANGES_FILE = "DOT_CHANGES_FILE"
"""Set for handler scripts: each line they append there is one change. A dot run
inside a handler hands its changes to the parent the same way."""


def _now() -> float:
    return time.monotonic()


@dataclass
class Changes:
    entries: list[str] = field(default_factory=list[str])
    phases: list[tuple[str, int]] = field(default_factory=list[tuple[str, int]])
    _phase: str | None = None
    _started: float = 0.0

    def note(self, what: str) -> None:
        """Record one change, phrased like ``linked ~/.gitconfig``."""
        self.entries.append(what)

    def read_file(self, path: Path) -> None:
        """Note each line a handler appended to ``path``."""
        try:
            text = path.read_text()
        except FileNotFoundError:
            return
        for line in text.splitlines():
            if line:
                self.note(line)

    def start(self, phase: str) -> None:
        now = _now()
        self._close(now)
        self._phase, self._started = phase, now

    def end(self) -> None:
        if self._phase is not None:
            self._close(_now())

    def _close(self, now: float) -> None:
        if self._phase is not None:
            self.phases.append((self._phase, int(now - self._started)))
            self._phase = None

    def summary(self) -> list[str]:
        self.end()
        lines = ["Summary"]
        lines += [f"  changed: {entry}" for entry in self.entries] or ["  No changes"]
        if self.phases:
            times = ", ".join(f"{name} {secs}s" for name, secs in self.phases)
            lines.append(f"  {times} (total {sum(secs for _, secs in self.phases)}s)")
        return lines

    def report(self) -> None:
        """Print the summary, or inside a handler, hand the changes to the dot run
        that started it."""
        parent = os.environ.get(CHANGES_FILE)
        if parent:
            with Path(parent).open("a") as handle:
                handle.writelines(f"{entry}\n" for entry in self.entries)
            return
        print("\n" + "\n".join(self.summary()), flush=True)

    def save(self, path: Path) -> None:
        """Write the run so far for the process that finishes it."""
        self.end()
        state = {"phases": [list(p) for p in self.phases], "changes": self.entries}
        path.write_text(json.dumps(state))

    @classmethod
    def load(cls, path: Path) -> Changes:
        data = cast(dict[str, Any], json.loads(path.read_text()))
        phases = [(str(name), int(secs)) for name, secs in data.get("phases", [])]
        return cls(entries=[str(e) for e in data.get("changes", [])], phases=phases)


RECORDER = Changes()
"""This process's changes; code that is not handed a recorder notes here."""
