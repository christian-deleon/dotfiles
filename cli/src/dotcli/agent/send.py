"""Messages between agent sessions: the origin header and delivery to a session's pane."""

from __future__ import annotations

import json
import os
import random
import tempfile
import time
from pathlib import Path

from dotcli.core import git, proc, tmux
from dotcli.projects.project import Project
from dotcli.wt.roster import Entry

NO_SESSION = 4
EXITED = 5
REFUSED = 6
JUST_LAUNCHED = 7
_SETTLE = 15
_PASTE_SETTLE = 0.8


def label(project: Project) -> str:
    """This worktree's branch, or its folder name when detached or at a bare root."""
    found = git.branch(project.top) if project.top else None
    return found or project.here.name


def header(project: Project) -> str:
    return f"[session message · from {project.name}/{label(project)} (session) · agent notice]"


def _paste(pane: str, body: str) -> bool:
    """Paste as one bracketed message, then submit. The body must not end in a newline,
    or a TUI may submit before the paste is complete."""
    buffer = f"dot-{os.getpid()}-{random.randrange(1 << 30)}"
    with tempfile.NamedTemporaryFile("w", prefix="dot-send.", delete_on_close=False) as file:
        file.write(body)
        file.close()
        if not tmux.run("load-buffer", "-b", buffer, file.name, quiet=False):
            return False
    if not tmux.run("paste-buffer", "-d", "-p", "-b", buffer, "-t", pane, quiet=False):
        tmux.run("delete-buffer", "-b", buffer)
        return False
    time.sleep(_PASTE_SETTLE)
    return tmux.run("send-keys", "-t", pane, "Enter", quiet=False)


def _opencode(path: Path, session: str, body: str) -> bool:
    """Queue the message behind a running turn through the OpenCode server."""
    data = json.dumps(
        {"text": body, "delivery": "queue"}, ensure_ascii=False, separators=(",", ":")
    )
    try:
        done = proc.capture(
            [
                "opencode",
                "api",
                "session.prompt",
                "--param",
                f"sessionID={session}",
                "--data",
                data,
            ],
            cwd=path,
            check=False,
        )
    except OSError:
        return False
    return done.returncode == 0


def _sandbox_of(pane: str) -> str | None:
    """The sandbox whose session runs in the pane on this tmux server."""
    from dotcli.sb import state

    found = state.pane(pane)
    server = os.environ.get("TMUX", "").split(",")[0]
    return found.sandbox if found is not None and found.tmux.split(",")[0] == server else None


def deliver(entry: Entry, body: str, *, force: bool = False) -> tuple[str, int]:
    """Deliver ``body`` to the entry's session: the result line and its exit code. Run for
    a sandbox (``DOT_SB_SANDBOX``, set only by the bridge), only that sandbox's sessions
    are reached."""
    name = entry.label
    session = entry.session
    if session is None:
        return f"{name}: no session", NO_SESSION
    sandbox = os.environ.get("DOT_SB_SANDBOX")
    boxed = _sandbox_of(session.pane)
    if sandbox and boxed != sandbox:
        return f"{name}: not in this sandbox; not sent", REFUSED
    if session.pane == os.environ.get("TMUX_PANE"):
        return f"{name}: is this session, skipped", NO_SESSION
    if session.state == "exited" or not session.running:
        return f"{name}: session has exited", EXITED
    if session.state == "blocked":
        return f"{name}: waiting on a question; not sent", REFUSED
    if session.state == "unknown" and not force:
        return (
            f"{name}: state unknown (session predates pane tags); not sent; close its window "
            "and run wta to reopen it tagged, or pass --force",
            REFUSED,
        )
    age = -1 if session.state_age is None else session.state_age
    if session.state == "starting" and 0 <= age < _SETTLE:
        return f"{name}: launched {age}s ago; retry shortly", JUST_LAUNCHED
    if session.tool == "opencode" and session.opencode_session and boxed is None:
        # A sandboxed OpenCode's server is out of the host opencode's reach.
        if not _opencode(entry.path, session.opencode_session, body):
            return f"{name}: opencode delivery failed", 1
    elif not _paste(session.pane, body):
        return f"{name}: tmux delivery failed", 1
    return f"{name}: sent ({session.tool}, {session.state})", 0
