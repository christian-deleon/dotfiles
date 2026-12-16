"""Bash completion for dot, generated from its click commands."""

from __future__ import annotations

from pathlib import Path

from dotcli.core import paths

COMPLETE_VAR = "_DOT_COMPLETE"


def source() -> str:
    from click.shell_completion import BashComplete

    from dotcli.main import cli

    return BashComplete(cli, {}, "dot", COMPLETE_VAR).source()


def cache_file() -> Path:
    return paths.xdg_cache() / "dotfiles" / "dot-completion.bash"


def write_cache() -> None:
    """Regenerate the cached script completions.d/dot.sh sources."""
    file = cache_file()
    text = source()
    if file.is_file() and file.read_text() == text:
        return
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text)
