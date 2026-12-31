"""Codename folders (``calm-otter``) for new worktrees.

A name is free only when no folder, branch or saved conversation uses it: a recycled
name would resume an unrelated conversation in the new folder. The mkdir is the
reservation, so runs in parallel never take the same name.
"""

from __future__ import annotations

import os
import random
from pathlib import Path

from dotcli.ai import history
from dotcli.core import git, proc
from dotcli.core.errors import DotError

ADJECTIVES = (
    "amber",
    "bold",
    "brisk",
    "calm",
    "clever",
    "crisp",
    "dapper",
    "eager",
    "fancy",
    "gentle",
    "glad",
    "golden",
    "hardy",
    "humble",
    "jolly",
    "keen",
    "kind",
    "lively",
    "lucky",
    "mellow",
    "merry",
    "misty",
    "nimble",
    "noble",
    "plucky",
    "polite",
    "proud",
    "quick",
    "quiet",
    "rapid",
    "rosy",
    "rustic",
    "sandy",
    "shiny",
    "silent",
    "sleek",
    "snappy",
    "sober",
    "solid",
    "spry",
    "steady",
    "sunny",
    "swift",
    "tidy",
    "vivid",
    "warm",
    "witty",
    "zesty",
)
NOUNS = (
    "acorn",
    "anchor",
    "badger",
    "basil",
    "beacon",
    "bison",
    "canyon",
    "cedar",
    "cobalt",
    "comet",
    "coral",
    "crane",
    "delta",
    "dune",
    "ember",
    "falcon",
    "fern",
    "finch",
    "fjord",
    "garnet",
    "gecko",
    "glacier",
    "harbor",
    "hazel",
    "heron",
    "island",
    "jasper",
    "kestrel",
    "lagoon",
    "lantern",
    "maple",
    "meadow",
    "mesa",
    "orchid",
    "otter",
    "pebble",
    "pine",
    "quartz",
    "raven",
    "reef",
    "river",
    "sparrow",
    "summit",
    "tundra",
    "walnut",
    "willow",
    "yarrow",
    "zephyr",
)
_TRIES = 60
_PLAIN_TRIES = 50
"""Tries before a random hex suffix joins the name."""


def _words(var: str, default: tuple[str, ...]) -> list[str]:
    return os.environ.get(var, "").split() or list(default)


class _Taken:
    """What past conversations hold, read once per search."""

    def __init__(self) -> None:
        self._antigravity: set[str] | None = None
        self._opencode: set[str] | None = None
        self._topsoil: set[str] | None = None

    def antigravity(self) -> set[str]:
        if self._antigravity is None:
            self._antigravity = set(history.antigravity_conversations())
        return self._antigravity

    def opencode(self) -> set[str]:
        if self._opencode is None:
            self._opencode = history.opencode_dirs()
        return self._opencode

    def topsoil(self) -> set[str]:
        if self._topsoil is None:
            self._topsoil = history.topsoil_dirs()
        return self._topsoil


def _free(root: Path, name: str, taken: _Taken, git_cwd: Path) -> bool:
    path = root / name
    if path.exists() or path.is_symlink():
        return False
    if proc.ok(
        ["git", "show-ref", "--verify", "--quiet", f"refs/heads/{name}"],
        cwd=git_cwd,
        env=git.safe_env(),
    ):
        return False
    if history.claude_project_dir(path).exists() or history.grok_sessions_dir(path).exists():
        return False
    return (
        str(path) not in taken.antigravity()
        and str(path) not in taken.opencode()
        and str(path) not in taken.topsoil()
    )


def reserve(root: Path, *, git_cwd: Path | None = None) -> Path:
    """Create a free codename folder under ``root`` and return it.

    ``git_cwd`` is the checkout ``git show-ref`` runs in when ``root`` is not one
    (a plain clone's ``<name>.worktrees`` directory). ``DOT_WT_CODENAME_ADJ`` and
    ``DOT_WT_CODENAME_NOUN`` replace the word lists.
    """
    adjectives = _words("DOT_WT_CODENAME_ADJ", ADJECTIVES)
    nouns = _words("DOT_WT_CODENAME_NOUN", NOUNS)
    taken = _Taken()
    where = git_cwd or root
    for attempt in range(_TRIES):
        name = f"{random.choice(adjectives)}-{random.choice(nouns)}"
        if attempt >= _PLAIN_TRIES:
            name += f"-{random.randrange(0x10000):04x}"
        if not _free(root, name, taken, where):
            continue
        try:
            (root / name).mkdir()
        except OSError:
            continue
        return root / name
    raise DotError(f"new: no free folder name under {root}")
