"""The harness, model and effort saved for a worktree, in ``ai-launch`` in its git dir."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from dotcli.core import git


@dataclass(frozen=True)
class Launch:
    harness: str | None
    model: str | None
    effort: str | None


def read(worktree: Path) -> Launch | None:
    """The saved settings; None when the worktree has none."""
    file = git.worktree_file(worktree, "ai-launch")
    if file is None or not file.is_file():
        return None
    values: dict[str, str] = {}
    for line in file.read_text().splitlines():
        key, _, value = line.partition("=")
        values[key] = value
    return Launch(
        values.get("harness") or None, values.get("model") or None, values.get("effort") or None
    )
