"""``dot wt``: the project's worktrees and their agent sessions."""

from __future__ import annotations

import click

from dotcli.core.errors import USAGE, DotError
from dotcli.main import DotGroup

_ARGS = {"ignore_unknown_options": True, "allow_interspersed_args": False}


@click.group(cls=DotGroup)
def group() -> None:
    """Work in the project's worktrees, one agent session each.

    A NAME is a branch, a worktree folder name, or a folder path. Sessions are found by
    the tmux pane options launches and hooks set (@ai_tool, @ai_wt, @ai_state).
    """


@group.command()
@click.option("--json", "as_json", is_flag=True, help="The roster as JSON, for agents.")
@click.option(
    "--files",
    is_flag=True,
    help="With --json: the files a rebase would conflict in (conflict_files).",
)
def ls(as_json: bool, files: bool) -> None:
    """Every worktree with its git state, agent session, claims, and the harness, model
    and effort saved for it.

    REBASE is the operation in progress, "conflicts" when rebasing onto the default branch
    would conflict, or "clean" when it is behind and would not.
    """
    from dotcli.core import git, ui
    from dotcli.projects.project import Project
    from dotcli.wt import roster
    from dotcli.wt.ls import notes, table

    git.require_merge_tree()
    project = Project.detect()
    entries = roster.load(project)
    if as_json:
        conflicts = roster.conflict_files(entries, project.here) if files else None
        ui.print_json(roster.as_json(entries, conflicts))
        return
    ui.out(table(entries))
    for note in notes(entries):
        ui.warn(note)


@group.command(context_settings=_ARGS)
@click.argument("command", nargs=-1, type=click.UNPROCESSED)
def each(command: tuple[str, ...]) -> None:
    """Run COMMAND in every worktree folder, one after another, going on after a failure;
    exit 1 if any failed. Put -- before a command with options."""
    from dotcli.projects.project import Project
    from dotcli.wt.each import each as run_each

    if not command:
        raise DotError("each: name a command (dot wt each -- <cmd> [args...])", USAGE)
    run_each(Project.detect(), command)


@group.command()
@click.argument("names", nargs=-1)
@click.option("--all", "all_", is_flag=True, help="Every worktree of the project.")
@click.option("--notify", is_flag=True, help="Tell each other moved worktree's agent session.")
def rebase(names: tuple[str, ...], all_: bool, notify: bool) -> None:
    """Fetch origin, bring the local default branch up to date, then rebase this worktree
    (or the NAMEs, or --all) onto it; detached folders without commits move to it.

    Skips uncommitted changes, an operation in progress, and another worktree whose agent
    is working or waiting on a question; a conflicted rebase is aborted. Exits 1 when one
    failed. DOT_NO_FETCH skips the fetch.
    """
    from dotcli.core import git
    from dotcli.projects.project import Project
    from dotcli.wt.rebase import rebase as run_rebase

    git.require_merge_tree()
    run_rebase(Project.detect(), names, all_=all_, notify=notify)
