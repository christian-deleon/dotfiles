"""Where things live: the dotfiles checkout, XDG directories, and dot's own state."""

from __future__ import annotations

import os
from pathlib import Path

PRODUCTION = Path.home() / ".dotfiles"


def dotfiles_dir() -> Path:
    """The checkout this dot runs from.

    ``bin/dot`` exports ``DOTFILES_DIR`` for the checkout it lives in, so a worktree's
    launcher works on that worktree. Without it, the package's own location decides.
    """
    env = os.environ.get("DOTFILES_DIR")
    if env:
        return Path(env).expanduser().resolve()
    return Path(__file__).resolve().parents[4]


def is_production(root: Path | None = None) -> bool:
    root = root or dotfiles_dir()
    return root.resolve() == PRODUCTION.resolve()


def agent_files_dir() -> Path:
    """The private agent-files checkout; worktrees of the dotfiles do not check it out."""
    env = os.environ.get("DOT_AGENT_FILES")
    return Path(env).expanduser() if env else PRODUCTION / "agent-files"


def _xdg(var: str, default: str) -> Path:
    value = os.environ.get(var)
    return Path(value) if value else Path.home() / default


def xdg_config() -> Path:
    return _xdg("XDG_CONFIG_HOME", ".config")


def xdg_data() -> Path:
    return _xdg("XDG_DATA_HOME", ".local/share")


def xdg_state() -> Path:
    return _xdg("XDG_STATE_HOME", ".local/state")


def xdg_cache() -> Path:
    return _xdg("XDG_CACHE_HOME", ".cache")


def named_root(name: str) -> Path | None:
    """The directory an ``install.check`` or tombstone root name stands for."""
    match name:
        case "apps":
            return Path("/Applications")
        case "xdg_config":
            return xdg_config()
        case "xdg_data":
            return xdg_data()
        case "xdg_state":
            return xdg_state()
        case "xdg_cache":
            return xdg_cache()
        case "home":
            return Path.home()
        case _:
            return None


def bin_dir() -> Path:
    value = os.environ.get("DOTFILES_BIN_DIR")
    return Path(value) if value else Path.home() / ".local/bin"


def state_dir() -> Path:
    """dot's own state; ``dotfiles`` keeps the paths earlier versions wrote."""
    return xdg_state() / "dotfiles"


def backup_dir() -> Path:
    """Where files are copied before dot replaces them."""
    value = os.environ.get("BACKUP_DIR")
    return Path(value) if value else Path.home() / "dotfiles_backup"


def localrc() -> Path:
    return Path.home() / ".localrc"
