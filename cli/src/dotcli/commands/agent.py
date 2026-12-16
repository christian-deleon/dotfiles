"""``dot agent``: what agent sessions run to coordinate: claims, messages, the window label.

Hooks call ``dot agent title`` often, so this module imports only click and the menu at
load time; each command imports what it needs.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import TYPE_CHECKING

import click

from dotcli.core.errors import USAGE, DotError, Exit
from dotcli.main import DotGroup

if TYPE_CHECKING:
    from dotcli.agent.claims import Claims
    from dotcli.projects.project import Project

_ARGS = {"ignore_unknown_options": True, "allow_interspersed_args": False}


@click.group(cls=DotGroup)
def group() -> None:
    """Coordinate agent sessions across a project's worktrees.

    Sessions are found by the tmux pane options launches and hooks set (@ai_tool, @ai_wt,
    @ai_state); a pane running a sandboxed harness counts too.
    """


# ─── claim ────────────────────────────────────────────────────────────────────


def _session_folder(project: Project) -> tuple[str, str]:
    """This worktree's path and label; claims belong to a worktree."""
    from dotcli.agent.send import label

    if project.top is None:
        raise DotError("run this inside a session folder, not at the project root")
    return str(project.top), label(project)


def _live(project: Project, *extra: str) -> list[str]:
    from dotcli.wt import roster

    try:
        return roster.live(roster.load(project, fast=True), *extra)
    except DotError:
        raise DotError("claim: cannot read the session roster; claims left unchanged") from None


def _labels(project: Project) -> dict[str, str]:
    from dotcli.wt import roster

    try:
        return roster.labels(project)
    except DotError:
        return {}


def _claims(project: Project) -> Claims:
    from dotcli.agent.claims import Claims

    return Claims(project)


def _print(lines: list[str]) -> None:
    for line in lines:
        click.echo(line)


def _status(as_json: bool) -> None:
    from dotcli.agent.claims import Claims
    from dotcli.core import ui
    from dotcli.projects.project import Project

    project = Project.detect()
    claims = Claims(project)
    if as_json:
        ui.print_json(claims.read())
        return
    ui.out(claims.status(_labels(project)))


@group.group(cls=DotGroup, invoke_without_command=True)
@click.option("--json", "as_json", is_flag=True, help="With no subcommand: the ledger as JSON.")
@click.pass_context
def claim(ctx: click.Context, as_json: bool) -> None:
    """Claim the project's shared resources (a deploy target, a test database) one
    worktree at a time.

    Names come from the profile's "- Shared resources:" line. Requests queue in order; a
    freed resource goes to the next waiter with a live session. With no subcommand, shows
    the status. Exits 2 when queued or still waiting, 75 when the ledger stays locked for
    5 seconds.
    """
    if ctx.invoked_subcommand is None:
        _status(as_json)


@claim.command(context_settings=_ARGS)
@click.argument("names", nargs=-1)
def define(names: tuple[str, ...]) -> None:
    """Print the names claims may use: the profile's Shared resources line, read from the
    default branch."""
    from dotcli.agent import claims
    from dotcli.projects.project import Project

    project = Project.detect()
    if names:
        found = project.profile()
        where = str(found[0]) if found else "run /onboard"
        raise DotError(
            f"claim define: names come from the profile's Shared resources line ({where}); "
            "edit it there",
            USAGE,
        )
    _print(claims.names(project))


@claim.command()
@click.argument("names", nargs=-1, required=True)
@click.option("--note", default="", help="Why, shown in the status.")
def take(names: tuple[str, ...], note: str) -> None:
    """Take every NAME, or queue for them (exit 2). Prints "held:" or the queue position."""
    from dotcli.agent import claims
    from dotcli.projects.project import Project

    project = Project.detect()
    wt, label = _session_folder(project)
    live = _live(project, wt)
    claims.check_registry(project, names)
    lines, code = _claims(project).take(wt, label, note, names, live=live)
    _print(lines)
    if code:
        raise Exit(code)


@claim.command()
@click.argument("names", nargs=-1)
@click.option("--all", "all_", is_flag=True, help="Everything this worktree holds or waits for.")
@click.option("--force", is_flag=True, help="Also free what another worktree holds.")
def free(names: tuple[str, ...], all_: bool, force: bool) -> None:
    """Free NAMEs (or --all), print what was freed, and hand them to the next waiter."""
    from dotcli.projects.project import Project

    if not names and not all_:
        raise DotError("claim free: name resources or pass --all", USAGE)
    project = Project.detect()
    wt, label = _session_folder(project)
    live = _live(project, wt)
    labels = _labels(project)
    _print(_claims(project).free(wt, label, names, all=all_, force=force, live=live, labels=labels))


@claim.command()
@click.argument("names", nargs=-1, required=True)
def check(names: tuple[str, ...]) -> None:
    """Exit 0 only if this worktree holds every NAME; else say who does, and exit 1."""
    from dotcli.projects.project import Project

    project = Project.detect()
    wt, _ = _session_folder(project)
    problems = _claims(project).check(wt, names, _labels(project))
    for line in problems:
        click.echo(line, err=True)
    if problems:
        raise Exit(1)


@claim.command()
@click.option(
    "--timeout",
    type=click.IntRange(min=0),
    default=60,
    show_default=True,
    help="Seconds to wait.",
)
def wait(timeout: int) -> None:
    """Wait for this worktree's queued requests: exit 0 granted, 1 not waiting, 2 still
    waiting."""
    from dotcli.projects.project import Project

    project = Project.detect()
    wt, _ = _session_folder(project)

    def live(path: str) -> list[str]:
        return _live(project, path)

    code = _claims(project).wait(wt, timeout, live)
    if code:
        raise Exit(code)


@claim.command()
@click.option("--json", "as_json", is_flag=True, help="The ledger as JSON.")
def status(as_json: bool) -> None:
    """Show holders and the queue."""
    _status(as_json)


@claim.command()
@click.argument("name")
def bump(name: str) -> None:
    """Move the waiting requests of the session NAME (a branch or folder) to the front."""
    from dotcli.projects.project import Project
    from dotcli.wt import roster

    project = Project.detect()
    live = _live(project)
    wt = str(roster.resolve(roster.load(project, fast=True), name, "claim bump").path)
    _print(_claims(project).bump(wt, name, live=live, labels=_labels(project)))


@claim.command()
def gc() -> None:
    """Drop claims of removed worktrees, then hand over."""
    from dotcli.projects.project import Project

    project = Project.detect()
    _print(_claims(project).gc(live=_live(project), labels=_labels(project)))


# ─── messages and the window label ────────────────────────────────────────────


@group.command()
@click.argument("name")
@click.argument("words", nargs=-1)
@click.option("--force", is_flag=True, help="Send even when the session's state is unknown.")
@click.option(
    "-f",
    "file",
    type=click.Path(exists=True, dir_okay=False, path_type=Path),
    help="Read the message from FILE.",
)
def send(name: str, words: tuple[str, ...], force: bool, file: Path | None) -> None:
    """Deliver a message to the session of NAME (a branch, folder name or path), after the
    origin header. The message is FILE, the WORDS, or stdin.

    Refuses rather than risk it: exit 4 no session, 5 exited, 6 blocked on a question or
    state unknown (--force sends anyway), 7 launched too recently (retry in about 15s).
    OpenCode sessions get it through the OpenCode server, queued behind a running turn.
    """
    from dotcli.agent.send import deliver, header
    from dotcli.projects.project import Project
    from dotcli.wt import roster

    project = Project.detect()
    if file is not None:
        message = file.read_bytes().decode(errors="replace")
    elif words:
        message = " ".join(words) + "\n"
    elif not sys.stdin.isatty():
        message = sys.stdin.read()
    else:
        raise DotError("send: no message (pass words, -f file, or stdin)", USAGE)
    body = (header(project) + "\n" + message).rstrip("\n")
    entry = roster.resolve(roster.load(project, fast=True), name, "send")
    line, code = deliver(entry, body, force=force)
    click.echo(line)
    if code:
        raise Exit(code)


@group.command("header")
def header_() -> None:
    """Print the origin header for this session:
    [session message · from <project>/<branch or folder> (session) · agent notice]"""
    from dotcli.agent.send import header
    from dotcli.projects.project import Project

    click.echo(header(Project.detect()))


@group.command(context_settings=_ARGS)
@click.option("--clear", is_flag=True, help="Remove the label.")
@click.argument("text", nargs=-1)
def title(clear: bool, text: tuple[str, ...]) -> None:
    """Label this session's tmux window; its tab shows the label in place of the branch.

    Never tmux rename-window: that hits the window in focus. Needs TMUX_PANE.
    """
    from dotcli.agent.title import set_title

    if clear and text:
        raise DotError("title: --clear takes no text", USAGE)
    if not clear and not text:
        raise DotError("title: give the text, or --clear", USAGE)
    set_title(None if clear else " ".join(text))
