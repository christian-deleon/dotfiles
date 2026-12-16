"""What a run changed on disk, for the summary `dot self update` and `install` print."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Changes:
    entries: list[str] = field(default_factory=list[str])

    def note(self, what: str) -> None:
        """Record one change, phrased like ``linked ~/.gitconfig``."""
        self.entries.append(what)


RECORDER = Changes()
"""This process's changes; code that is not handed a recorder notes here."""
