"""The harness registry: names, where each keeps its config, which are enabled, and the
command-line flags launches use."""

from __future__ import annotations

import os
import re
import shutil
from collections.abc import Sequence
from pathlib import Path

from dotcli.engine.model import HARNESSES, Profile

_ALIASES = {
    "claude": ("cl", "cca", "claude"),
    "grok": ("gr", "gra", "grok"),
    "opencode": ("oc", "oca", "opencode"),
    "antigravity": ("ag", "aga", "agy", "antigravity"),
    "topsoil": ("to", "toa", "topsoil"),
}
_NAMES = {
    "claude": "Claude Code",
    "grok": "Grok",
    "opencode": "OpenCode",
    "antigravity": "Antigravity",
    "topsoil": "Topsoil",
}
_CONFIG_DIRS = {
    "claude": ".claude",
    "grok": ".grok",
    "opencode": ".config/opencode",
    "antigravity": ".gemini/config",
    "topsoil": ".topsoil",
}
_INSTRUCTIONS = {
    "claude": "CLAUDE.md",
    "grok": "AGENTS.md",
    "opencode": "AGENTS.md",
    "antigravity": "AGENTS.md",
    "topsoil": "AGENTS.md",
}
_BINARIES = {
    "claude": "claude",
    "grok": "grok",
    "opencode": "opencode",
    "antigravity": "agy",
    "topsoil": "topsoil",
}
_SHORTCUTS = {
    "cl": "claude",
    "cca": "claude --permission-mode bypassPermissions",
    "gr": "grok --trust",
    "gra": "grok --always-approve --trust",
    "oc": "opencode",
    "oca": "opencode --auto",
    "ag": "agy",
    "aga": "agy --dangerously-skip-permissions",
    "to": "topsoil",
    "toa": "topsoil --permission-mode bypass",
}
"""What the shortcuts in .aliases run. Launches run outside an interactive shell, where
aliases do not expand."""
_MODEL_FLAGS = {
    "claude": (("--model",), "--model", ("--effort",), "--effort"),
    "agy": (("--model",), "--model", ("--effort",), "--effort"),
    "grok": (("--model", "-m"), "-m", ("--reasoning-effort", "--effort"), "--reasoning-effort"),
    "topsoil": (("--model", "-m"), "--model", ("--effort",), "--effort"),
}
"""Per binary: the words that already set a model, the flag to add, the same for effort.
OpenCode takes no per-session model or effort."""
_RESUME = {"grok": "-r", "opencode": "-s"}
_MODEL_HOMES = {"opus": "claude", "sonnet": "claude", "haiku": "claude"}


_PROCESS = re.compile(r"(claude|grok|opencode|agy|topsoil)(\.exe)?")
"""Process names of running harnesses; OpenCode's npm build runs as opencode.exe on Linux too."""
_AUTO_APPROVE = re.compile(
    r"bypassPermissions|--dangerously-skip-permissions|--always-approve|--auto(\s|$)"
    r"|--mode(=|\s+)auto(\s|$)"
    r"|--permission-mode(=|\s+)bypass(\s|$)"
    r"|--yes(\s|$)"
)


def binary(harness: str) -> str:
    return _BINARIES[harness]


def process(comm: str) -> str | None:
    """The harness binary a process name (``ps`` ucomm, a path allowed) belongs to."""
    found = _PROCESS.fullmatch(comm.rpartition("/")[2])
    if found is None or (found[2] and found[1] != "opencode"):
        return None
    return found[1]


def auto_approve(args: str) -> bool:
    """Whether a harness command line skips permission prompts."""
    return _AUTO_APPROVE.search(args) is not None


def normalize(name: str) -> str | None:
    """The harness a short name such as ``cca`` or ``agy`` stands for."""
    for harness, aliases in _ALIASES.items():
        if name in aliases:
            return harness
    return None


def of_command(command: str) -> str | None:
    """The harness a command line's first word (a shortcut, binary or path) runs."""
    word = command.split(" ", 1)[0].rpartition("/")[2]
    if word == "opencode.exe":
        word = "opencode"
    return normalize(word)


def expand(tool: str) -> str:
    """The command with a shortcut as its first word spelled out."""
    first, sep, rest = tool.partition(" ")
    return _SHORTCUTS.get(first, first) + sep + rest


def auto(tool: str) -> str:
    """The command with a harness name or shortcut as its first word swapped for that
    harness's auto-approve alias, which skips permission prompts."""
    first, sep, rest = tool.partition(" ")
    found = normalize(first)
    return (cli(found)[0] if found else first) + sep + rest


def model_args(
    binary: str, model: str | None, effort: str | None, words: Sequence[str]
) -> list[str]:
    """The flags that start ``binary`` on ``model`` and ``effort``, leaving out what the
    command's ``words`` already set."""
    flags = _MODEL_FLAGS.get(binary)
    if flags is None:
        return []
    model_words, model_flag, effort_words, effort_flag = flags
    out: list[str] = []
    if model and not any(w in words for w in model_words):
        out += [model_flag, model]
    if effort and not any(w in words for w in effort_words):
        out += [effort_flag, effort]
    return out


def model_fits(model: str, harness: str) -> bool:
    """Whether a model saved before launches recorded their harness can be passed to
    ``harness``: another harness's shorthand would fail there."""
    home = "grok" if model.startswith("grok-") else _MODEL_HOMES.get(model)
    return home is None or home == harness


def prompt_arg(binary: str, var: str) -> str:
    """The shell words that pass the prompt held in variable ``var``. OpenCode's
    positional argument is a directory, and Antigravity's prompt is a flag."""
    if binary == "opencode":
        return f'--prompt="${var}"'
    if binary == "agy":
        return f'-i "${var}"'
    return f'"${var}"'


def resume_args(harness: str, session: str) -> list[str] | None:
    """The flags that resume one session by id; None for harnesses that cannot."""
    flag = _RESUME.get(harness)
    return [flag, session] if flag else None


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
    if harness in ("claude", "antigravity", "topsoil"):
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
