"""The harness registry: names, where each keeps its config, and which are enabled."""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from dotcli.engine.model import HARNESSES, Profile

_ALIASES = {
    "claude": ("cl", "cca", "claude"),
    "grok": ("gr", "gra", "grok"),
    "opencode": ("oc", "oca", "opencode"),
    "antigravity": ("ag", "aga", "agy", "antigravity"),
}
_NAMES = {
    "claude": "Claude Code",
    "grok": "Grok",
    "opencode": "OpenCode",
    "antigravity": "Antigravity",
}
_CONFIG_DIRS = {
    "claude": ".claude",
    "grok": ".grok",
    "opencode": ".config/opencode",
    "antigravity": ".gemini/config",
}
_INSTRUCTIONS = {
    "claude": "CLAUDE.md",
    "grok": "AGENTS.md",
    "opencode": "AGENTS.md",
    "antigravity": "AGENTS.md",
}
_BINARIES = {"claude": "claude", "grok": "grok", "opencode": "opencode", "antigravity": "agy"}


def normalize(name: str) -> str | None:
    """The harness a short name such as ``cca`` or ``agy`` stands for."""
    for harness, aliases in _ALIASES.items():
        if name in aliases:
            return harness
    return None


def cli(harness: str) -> tuple[str, str]:
    """The interactive alias and its resume command, as AI_TOOL / AI_TOOL_RESUME hold them."""
    alias = _ALIASES[harness][1]
    return alias, f"{alias} -c"


def label(harness: str) -> str:
    alias, resume = cli(harness)
    return f"{_NAMES[harness]} — {alias}, resume: {resume}"


def config_dir(harness: str, home: Path) -> Path:
    return home / _CONFIG_DIRS[harness]


def skills_dir(harness: str, home: Path) -> Path:
    return config_dir(harness, home) / "skills"


def instructions(harness: str, home: Path) -> Path:
    """The user-level instructions file the harness loads in every session."""
    return config_dir(harness, home) / _INSTRUCTIONS[harness]


def installed(harness: str, home: Path) -> bool:
    """On PATH, or where its installer puts it. OpenCode's item is config-only (its
    binary may come from mise or npm), so its stowed config dir also counts."""
    binary = _BINARIES[harness]
    if shutil.which(binary):
        return True
    if harness == "opencode":
        return config_dir(harness, home).is_dir()
    if harness in ("claude", "antigravity"):
        return os.access(home / ".local/bin" / binary, os.X_OK)
    return False


def allowed(harness: str, profile: Profile | None) -> bool:
    """May it be installed here? Always, unless a profile leaves it out."""
    return profile is None or harness in profile.items


def enabled(harness: str, profile: Profile | None, home: Path) -> bool:
    """With a profile, its items decide; without one, whatever is installed."""
    return harness in profile.items if profile else installed(harness, home)


def enabled_list(profile: Profile | None, home: Path) -> tuple[str, ...]:
    return tuple(h for h in HARNESSES if enabled(h, profile, home))
