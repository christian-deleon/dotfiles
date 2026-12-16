"""Where harness config is rendered: a dotfiles checkout, a home, a profile, harnesses."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotcli.core import changes, fs, paths
from dotcli.core.changes import Changes
from dotcli.engine.model import Profile


@dataclass
class Target:
    root: Path
    """The dotfiles checkout whose ``ai/`` is the source."""
    home: Path
    profile: Profile | None
    harnesses: tuple[str, ...]
    """The harnesses to configure; any other is left alone."""
    changes: Changes = field(default_factory=lambda: changes.RECORDER)

    @classmethod
    def host(cls) -> Target:
        """This machine: the running checkout, this user's home and the active profile."""
        from dotcli.ai import harness
        from dotcli.engine import profiles

        root = paths.dotfiles_dir()
        home = Path.home()
        profile = profiles.active(root)
        return cls(root, home, profile, harness.enabled_list(profile, home))

    @property
    def ai(self) -> Path:
        return self.root / "ai"

    @property
    def live(self) -> bool:
        """This user's own home: host services, tmux and XDG variables apply to it."""
        return self.home == Path.home()

    def xdg(self, var: str, default: str) -> Path:
        """An XDG base directory; the environment only speaks for the live home."""
        value = os.environ.get(var) if self.live else None
        return Path(value) if value else self.home / default

    @property
    def backup_dir(self) -> Path:
        value = os.environ.get("BACKUP_DIR") if self.live else None
        return Path(value) if value else self.home / "dotfiles_backup"

    def tilde(self, path: Path) -> str:
        return fs.tilde(path, self.home)
