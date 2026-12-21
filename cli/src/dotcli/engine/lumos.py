"""Whether interactive shells load Lumos for the active profile.

The record is machine-local, next to ``.active-profile``: one profile name per
line. ``.commonrc`` skips ``enable -f`` when the active profile is listed.
"""

from __future__ import annotations

from pathlib import Path

from dotcli.core.errors import DotError
from dotcli.engine import profiles


def state_file(root: Path) -> Path:
    return root / ".lumos-disabled"


def disabled_profiles(root: Path) -> list[str]:
    try:
        text = state_file(root).read_text()
    except FileNotFoundError:
        return []
    names: list[str] = []
    seen: set[str] = set()
    for line in text.splitlines():
        name = line.strip()
        if name and name not in seen:
            names.append(name)
            seen.add(name)
    return names


def disabled(root: Path, profile: str | None = None) -> bool:
    """True when shells for ``profile`` (default: the active one) skip Lumos."""
    name = profile if profile is not None else profiles.active_name(root)
    return bool(name) and name in disabled_profiles(root)


def disable(root: Path) -> str:
    """Record that the active profile skips Lumos. Returns that profile's name."""
    name = _require_profile(root)
    names = disabled_profiles(root)
    if name not in names:
        names.append(name)
        _write(root, names)
    return name


def enable(root: Path) -> str:
    """Drop the active profile from the skip list. Returns that profile's name."""
    name = _require_profile(root)
    names = disabled_profiles(root)
    if name in names:
        _write(root, [n for n in names if n != name])
    return name


def _require_profile(root: Path) -> str:
    name = profiles.active_name(root)
    if not name:
        raise DotError("No active profile")
    return name


def _write(root: Path, names: list[str]) -> None:
    path = state_file(root)
    if not names:
        path.unlink(missing_ok=True)
        return
    path.write_text("".join(f"{name}\n" for name in names))
