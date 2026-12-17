"""The label of this session's tmux window, which its tab shows in place of the branch."""

from __future__ import annotations

import os
from pathlib import Path

from dotcli.core import git, tmux
from dotcli.core.errors import FAILURE, DotError, Exit


def set_title(text: str | None) -> None:
    """Label the window, or clear the label when ``text`` is None.

    A worktree window keeps the label in its git dir as well (``ai-title``), since tmux
    forgets window options on a restart and reopening the window puts it back.
    """
    pane = os.environ.get("TMUX_PANE")
    if not pane:
        raise DotError("title: not inside tmux")
    wt = tmux.option(pane, "@ai_wt")
    file = git.worktree_file(Path(wt), "ai-title") if wt else None
    if text is None:
        if not tmux.unset_option(pane, "@ai_title", quiet=False):
            raise Exit(FAILURE)
        if file:
            file.unlink(missing_ok=True)
        return
    if not tmux.set_option(pane, "@ai_title", text, quiet=False):
        raise Exit(FAILURE)
    if file:
        try:
            file.write_text(text + "\n")
        except OSError as err:
            raise DotError(f"title: cannot save it in {file}: {err.strerror}") from None
