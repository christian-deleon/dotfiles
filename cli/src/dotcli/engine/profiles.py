"""Profiles: which exist, which fit this host, and which one is active."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from dotcli.core import paths
from dotcli.core.errors import DotError
from dotcli.engine.host import Host
from dotcli.engine.model import Profile, load_profile


@dataclass(frozen=True)
class CoreExtra:
    name: str
    preselect: tuple[str, ...]
    """Predicates under which the manual picker selects it by default."""
    description: str


CORE_EXTRAS = (
    CoreExtra("git-submodules", (), "Initialize .ssh and tpm submodules"),
    CoreExtra("git-config", (), "Symlink .gitconfig and set name/email/signing"),
    CoreExtra("ssh-config", (), "Generate ~/.ssh/config (1Password SSH agent)"),
    CoreExtra("ai-tool", (), "Default AI CLI from the profile (or pick one)"),
    CoreExtra("omarchy-themes", ("omarchy",), "Choose Omarchy theme submodules to install"),
    CoreExtra("default-terminal", ("omarchy",), "Set Alacritty as the Omarchy default terminal"),
)

_PIN = re.compile(r'^export DOTFILES_PROFILE="?([^"]*)"?$')


def directory(root: Path) -> Path:
    return root / "profiles"


def path(root: Path, name: str) -> Path:
    return directory(root) / f"{name}.yaml"


def state_file(root: Path) -> Path:
    return root / ".active-profile"


def names(root: Path) -> list[str]:
    """Profile names, without templates (files starting with ``_`` or ``.``)."""
    folder = directory(root)
    if not folder.is_dir():
        return []
    return sorted(f.stem for f in folder.glob("*.yaml") if not f.name.startswith(("_", ".")))


def load(root: Path, name: str) -> Profile:
    file = path(root, name)
    if not file.is_file():
        raise DotError(f"Profile not found: {name}")
    return load_profile(file)


def compatible(profile: Profile, host: Host) -> bool:
    return host.requires_met(profile.requires)


def active_name(root: Path) -> str | None:
    """The active profile's name, whether or not its file exists.

    ``DOTFILES_PROFILE`` wins over ``.active-profile``, unless ``.commonrc`` copied
    it from that file at shell start (``DOTFILES_PROFILE_FROM_STATE``): then the
    file is newer.
    """
    env = os.environ.get("DOTFILES_PROFILE")
    if env and not os.environ.get("DOTFILES_PROFILE_FROM_STATE"):
        return env
    try:
        name = state_file(root).read_text().replace("\n", "")
    except FileNotFoundError:
        return None
    return name or None


def active(root: Path) -> Profile | None:
    """The active profile, or None when there is none or its file is gone."""
    name = active_name(root)
    if not name or not path(root, name).is_file():
        return None
    return load_profile(path(root, name))


def pinned(localrc: Path | None = None) -> str | None:
    """The profile ``~/.localrc`` pins with ``export DOTFILES_PROFILE=``; its last line wins."""
    try:
        text = (localrc or paths.localrc()).read_text()
    except FileNotFoundError:
        return None
    found = [m.group(1) for line in text.splitlines() if (m := _PIN.match(line))]
    return found[-1] if found and found[-1] else None


def for_install(root: Path, name: str, host: Host) -> Profile:
    """The profile ``name`` once it may be installed here: it exists, no other is pinned,
    and this host meets its ``requires``."""
    profile = load(root, name)
    pin = pinned()
    if pin and pin != name:
        raise DotError(
            f"DOTFILES_PROFILE={pin} is pinned in ~/.localrc — change it there before "
            f"switching to {name}"
        )
    if not compatible(profile, host):
        raise DotError(f"Profile '{name}' requirements not met on this host")
    return profile
