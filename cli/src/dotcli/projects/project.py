"""The project a command runs in, worked out from the current folder.

Its root is the folder holding the shared git dir: a bare project's root, which holds
every worktree, or a plain clone's top folder. The root's name keys the project's
private home in agent-files.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from dotcli.core import git, paths

_LEGACY_HEADING = re.compile(rb"## Project profile[ \t\n\r\f\v]*")


def home_of(name: str) -> Path:
    """The private home of the project named ``name``."""
    return paths.agent_files_dir() / "projects" / name


@dataclass(frozen=True)
class Project:
    root: Path
    common_dir: Path
    bare: bool
    top: Path | None
    """The calling worktree; None at a bare project's root."""

    @classmethod
    def detect(cls, cwd: Path | None = None) -> Project:
        from dotcli.sb import state

        try:
            here = cwd or Path.cwd()
        except FileNotFoundError:
            here = None  # a deleted folder, which git below reports
        if here is not None:
            state.guard(here)
        common = git.common_dir(cwd)
        return cls(
            root=Path(os.path.realpath(common)).parent,
            common_dir=common,
            bare=git.is_bare(common),
            top=git.toplevel(cwd),
        )

    @property
    def name(self) -> str:
        return self.root.name

    @property
    def home(self) -> Path:
        """The private home: agent-files/projects/<name>/."""
        return home_of(self.name)

    @property
    def here(self) -> Path:
        """The calling worktree, or the root when called from a bare project's root."""
        return self.top or self.root

    @property
    def worktree_parent(self) -> Path:
        """Where dot wt new puts codename folders.

        A bare project keeps worktrees beside ``.git``. A plain clone, which is what a
        desktop app opens, keeps them in a sibling ``<name>.worktrees`` directory so the
        clone's own checkout stays the branch it already has.
        """
        if self.bare:
            return self.root
        return self.root.parent / f"{self.root.name}.worktrees"

    @property
    def linked(self) -> bool:
        """The calling folder is a linked worktree, not a main checkout or a bare root."""
        own = git.git_dir(self.here)
        return own is not None and os.path.realpath(own) != os.path.realpath(self.common_dir)

    def worktrees(self) -> list[Path]:
        return [w.path for w in git.worktrees(self.here)]

    def default_branch(self) -> str | None:
        return git.default_branch(self.here)

    def state_dir(self) -> Path:
        """Where wt and agent keep the project's state: <common dir>/orchestrate."""
        state = self.common_dir / "orchestrate"
        state.mkdir(parents=True, exist_ok=True)
        return state

    def profile(self) -> tuple[Path, str] | None:
        """The profile /onboard wrote and where it was found: the worktree's
        .agents/profile.md, else profile.md beside a linked AGENTS.md, else the
        private home's."""
        here = self.here
        found = here / ".agents/profile.md"
        if found.is_file():
            return found, "worktree"
        agents = here / "AGENTS.md"
        if agents.is_symlink():
            found = Path(os.path.realpath(agents)).parent / "profile.md"
            if found.is_file():
                return found, "overlay"
        found = self.home / "profile.md"
        if found.is_file():
            return found, "private home"
        return None

    def legacy_profile(self) -> bytes | None:
        """A profile still kept as a ``## Project profile`` section of AGENTS.md."""
        agents = self.here / "AGENTS.md"
        if not agents.is_file():
            return None
        section: list[bytes] = []
        for line in agents.read_bytes().split(b"\n"):
            if _LEGACY_HEADING.fullmatch(line):
                section.append(line)
            elif section and line.startswith(b"## "):
                break
            elif section:
                section.append(line)
        if not section:
            return None
        return b"\n".join(section).rstrip(b"\n") + b"\n"
