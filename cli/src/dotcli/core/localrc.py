"""The parts of ``~/.localrc`` dot reads and writes: the AI_TOOL block and the profile pin.

``~/.localrc`` is the user's untracked shell file; dot only rewrites its own lines.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path

from dotcli.core import paths

_PIN = re.compile(r'^export DOTFILES_PROFILE="?([^"]*)"?$')
_AI_TOOL = re.compile(r"^export AI_TOOL=")
_AI_TOOL_LINES = re.compile(r"^export AI_TOOL(_RESUME|_PIPE)?=")
_AI_TOOL_COMMENT = "# AI CLI tool"
_QUOTED = re.compile(r'^"(.*)"$')


def _lines(path: Path | None) -> list[str] | None:
    try:
        return (path or paths.localrc()).read_text().splitlines()
    except FileNotFoundError:
        return None


def pinned_profile(path: Path | None = None) -> str | None:
    """The profile pinned with ``export DOTFILES_PROFILE=``; its last line wins."""
    found = [m.group(1) for line in _lines(path) or () if (m := _PIN.match(line))]
    return found[-1] if found and found[-1] else None


def ai_tool(path: Path | None = None) -> str | None:
    """The first ``export AI_TOOL=`` value, without surrounding double quotes."""
    for line in _lines(path) or ():
        if _AI_TOOL.match(line):
            return _QUOTED.sub(r"\1", line.removeprefix("export AI_TOOL="))
    return None


def assigned(name: str, path: Path | None = None) -> str | None:
    """The last literal ``[export ]NAME=value`` in the file, quotes removed.

    Only literal values: the file is not run, so ``$(…)`` or ``$VAR`` stay as written.
    """
    pattern = re.compile(rf"^(?:export\s+)?{re.escape(name)}=(.*)$")
    found: str | None = None
    for line in _lines(path) or ():
        if m := pattern.match(line):
            value: str = m.group(1).strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            found = value
    return found


def write_ai_tool(
    tool: str, resume: str, *, path: Path | None = None, backup: Callable[[Path], None]
) -> None:
    """Replace the AI_TOOL / AI_TOOL_RESUME block, and the AI_TOOL_PIPE line older
    versions wrote, with one at the end of the file. ``backup`` gets the file before it
    is rewritten."""
    file = path or paths.localrc()
    lines = _lines(file)
    if lines is not None and any(_AI_TOOL_LINES.match(line) for line in lines):
        backup(file)
        kept = [
            line
            for line in lines
            if not _AI_TOOL_LINES.match(line) and not line.startswith(_AI_TOOL_COMMENT)
        ]
        file.write_text("".join(f"{line}\n" for line in kept))
    lead = "\n" if file.exists() and file.stat().st_size else ""
    with file.open("a") as handle:
        handle.write(
            f"{lead}{_AI_TOOL_COMMENT} (tav, wtc, wta)\n"
            f'export AI_TOOL="{tool}"\n'
            f'export AI_TOOL_RESUME="{resume}"\n'
        )
