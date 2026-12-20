"""Profiles: which exist, which fit this host, and which one is active."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotcli.core import localrc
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


def directory(root: Path) -> Path:
    return root / "profiles"


def path(root: Path, name: str) -> Path:
    return directory(root) / f"{name}.yaml"


def state_file(root: Path) -> Path:
    return root / ".active-profile"


def override_file(root: Path) -> Path:
    return root / ".active-profile-forced"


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


def unmet(profile: Profile, host: Host) -> list[str]:
    """The ``requires`` predicates this host does not meet."""
    return [p for p in profile.requires if not host.has(p)]


def set_override(root: Path, name: str | None) -> None:
    """Record that ``name`` was installed though its ``requires`` were not detected."""
    if name:
        override_file(root).write_text(f"{name}\n")
    else:
        override_file(root).unlink(missing_ok=True)


def active_compatible(root: Path, profile: Profile, host: Host) -> bool:
    """``compatible`` for the active profile, honoring an override kept when it was installed."""
    try:
        kept = override_file(root).read_text().strip()
    except FileNotFoundError:
        kept = ""
    if kept and kept == profile.name and kept == active_name(root):
        host.assume(profile.requires)
    return compatible(profile, host)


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


def for_install(root: Path, name: str, host: Host, *, force: bool = False) -> Profile:
    """The profile ``name`` once it may be installed here: it exists, no other is pinned,
    and this host meets its ``requires``. With ``force`` the host assumes them instead."""
    profile = load(root, name)
    pin = localrc.pinned_profile()
    if pin and pin != name:
        raise DotError(
            f"DOTFILES_PROFILE={pin} is pinned in ~/.localrc — change it there before "
            f"switching to {name}"
        )
    if force:
        host.assume(profile.requires)
    elif not compatible(profile, host):
        raise DotError(
            f"Profile '{name}' requirements not met on this host "
            f"(not detected: {', '.join(unmet(profile, host))}); --force installs it anyway"
        )
    return profile
