"""The fzf browser behind a bare ``dot recall``. It searches while you type, by words
and by meaning; Tab freezes what was found and filters it by its letters, and Tab again goes
back."""

from __future__ import annotations

import shlex
import subprocess
import tempfile
from pathlib import Path

from dotcli.core import paths, proc
from dotcli.core.errors import DotError
from dotcli.recall import qmd
from dotcli.recall.config import Source

_KEYS = "Tab: filter these results · Enter: read · Esc: leave"
_BACK = "Tab: back to searching · Enter: read · Esc: leave"
_PAUSE = 0.12
"""Seconds without a key before a search starts."""


def _swap(state: Path) -> str:
    """What Tab does, as a script that prints fzf's next actions. The question waits in a file
    while the prompt holds the filter."""
    asked, header = shlex.quote(str(state / "asked")), shlex.quote(str(state / "header"))
    return f"""
        if [ "$FZF_INPUT_STATE" = disabled ]; then
            printf %s "$FZF_QUERY" > {asked}
            {{ printf 'Results for: '; cat {asked}; printf '\\n%s' '{_BACK}'; }} > {header}
            printf %s 'unbind(change)+clear-query+enable-search+change-prompt(filter > )+first'
        else
            printf %s '{_KEYS}' > {header}
            printf %s 'disable-search+transform-query(cat {asked})+change-prompt(search > )'
            printf %s '+rebind(change)'
        fi
        printf %s '+transform-header(cat {header})'
    """


def _reader() -> str:
    """Opens an entry at its line. Read-only where the editor can: entries are generated, so
    an edit would be lost."""
    if proc.which("nvim"):
        return "nvim -R +{2} -- {1}"
    return "${EDITOR:-vi} {1}"


def browse(source: Source, options: list[str]) -> None:
    """Search ``source`` interactively; ``options`` are ``dot recall search``'s own."""
    if not proc.which("fzf"):
        raise DotError("browsing needs fzf; dot recall search <question> does not")
    # Before the first key: fzf kills a search that a newer one replaces.
    qmd.serve(source)
    dot = str(paths.dotfiles_dir() / "bin/dot")
    again = shlex.join([dot, "recall", "search", "--rows", "-p", source.name, *options])
    show = "cat -- {1}"
    if proc.which("bat"):
        show = "bat --color=always --style=plain --highlight-line {2} -- {1}"
    spot = "wrap,+{2}-/3"
    with tempfile.TemporaryDirectory(prefix="dot-recall-") as folder:
        done = subprocess.run(
            [
                "fzf",
                "--disabled",
                "--ansi",
                "--layout=reverse",
                "--delimiter=\t",
                "--with-nth=3",
                "--tiebreak=index",
                "--no-hscroll",
                "--with-shell=sh -c",
                f"--border-label= {source.name} ",
                "--border",
                "--prompt=search > ",
                f"--header={_KEYS}",
                f"--preview={show}",
                f"--preview-window=right,55%,{spot},<60(down,55%,{spot})",
                f"--bind=change:reload:sleep {_PAUSE}; {again} -- {{q}}",
                f"--bind=enter:execute:{_reader()}",
                f"--bind=tab:transform:{_swap(Path(folder))}",
            ],
            stdin=subprocess.DEVNULL,
            check=False,
        )
    if done.returncode not in (0, 1, 130):
        raise DotError("fzf failed")
