"""tmux as argv lists, on whatever server the environment reaches ($TMUX, else the default).

Every call tolerates a missing tmux or server: queries come back empty, changes report
failure. ``scope`` picks the option level: ``w`` window, ``p`` pane.
"""

from __future__ import annotations

import subprocess
from collections.abc import Sequence

from dotcli.core import proc


def installed() -> bool:
    return proc.which("tmux") is not None


def _run(args: Sequence[str], *, quiet: bool) -> subprocess.CompletedProcess[str] | None:
    try:
        return subprocess.run(
            ["tmux", *args],
            check=False,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL if quiet else None,
        )
    except FileNotFoundError:
        return None


def run(*args: str, quiet: bool = True) -> bool:
    """True when tmux exits 0; its stdout is discarded, its stderr too when ``quiet``."""
    done = _run(args, quiet=quiet)
    return done is not None and done.returncode == 0


def output(*args: str) -> str | None:
    """stdout without its trailing newline; None when tmux fails."""
    done = _run(args, quiet=True)
    if done is None or done.returncode != 0:
        return None
    return done.stdout.removesuffix("\n")


def option(target: str, name: str, *, scope: str = "w") -> str:
    """The option's value at that level, or empty when it is unset."""
    return output("show-options", f"-{scope}qv", "-t", target, name) or ""


def set_option(target: str, name: str, value: str, *, scope: str = "w", quiet: bool = True) -> bool:
    return run("set-option", f"-{scope}", "-t", target, name, value, quiet=quiet)


def unset_option(target: str, name: str, *, scope: str = "w", quiet: bool = True) -> bool:
    return run("set-option", f"-{scope}u", "-t", target, name, quiet=quiet)


def panes(fields: Sequence[str]) -> list[list[str]] | None:
    """One row of ``fields`` (tmux formats) per pane on the server; None without one.
    ``#{@option}`` resolves the pane's option, then its window's."""
    listed = output("list-panes", "-a", "-F", "\t".join(fields))
    if listed is None:
        return None
    return [line.split("\t") for line in listed.split("\n") if line]
