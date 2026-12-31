"""``dot wt``: the project's worktrees and their agent sessions."""

from __future__ import annotations

from pathlib import Path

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


_PROMPT = click.option("-p", "--prompt", "text", metavar="TEXT", help="The agent's first prompt.")
_PROMPT_FILE = click.option(
    "-f",
    "--prompt-file",
    "file",
    type=click.Path(dir_okay=False, path_type=Path),
    help="Read the first prompt from FILE (wins over -p).",
)
_SWITCH = click.option("--switch", is_flag=True, help="Go to the window (default: stay put).")
_NO_SWITCH = click.option(
    "-n",
    "--no-switch",
    "no_switch",
    is_flag=True,
    hidden=True,
    help="Stay put, even with --switch.",
)
_SANDBOX = click.option(
    "--sandbox/--no-sandbox",
    default=None,
    help="Run this worktree's agents in the project's sandbox (the default when it has "
    "one), or on the host; kept for the worktree until the other flag.",
)


@group.command()
@click.argument("branch", required=False)
@click.argument("base", required=False)
@click.option("-j", "--job", help="Take the model and effort from ai/models.yaml's JOB.")
@click.option("-m", "--model", help="The model (overrides -j).")
@click.option("-e", "--effort", help="The effort (overrides -j).")
@_PROMPT
@_PROMPT_FILE
@_SWITCH
@_NO_SWITCH
@_SANDBOX
@click.option("--no-window", is_flag=True, help="Create only the worktree; print its path.")
def new(
    branch: str | None,
    base: str | None,
    job: str | None,
    model: str | None,
    effort: str | None,
    text: str | None,
    file: Path | None,
    switch: bool,
    no_switch: bool,
    sandbox: bool | None,
    no_window: bool,
) -> None:
    """Open a session in a new codename folder.

    A bare project (``<project>/.git``) keeps the folder beside its other worktrees.
    A plain clone, which a desktop app opens, keeps it in ``<name>.worktrees`` next
    to the clone. ``--no-window`` prints that path and starts no tmux session.

    BRANCH is checked out (fast-forwarded to origin's), tracked from origin, or created
    from BASE or the latest default branch; without it the folder starts detached there.
    A BRANCH checked out elsewhere opens that worktree instead. The harness comes from
    the project's harness (dot project harness), else AI_TOOL (dot ai tool); it, the
    model and the effort are saved for later launches.
    DOT_NO_FETCH skips the fetch; DOT_WT_CODENAME_ADJ / _NOUN replace the name lists.
    """
    from dotcli.wt.start import Prompt
    from dotcli.wt.start import new as start_new

    start_new(
        branch,
        base,
        job=job,
        model=model,
        effort=effort,
        prompt=Prompt(text, file),
        switch=switch and not no_switch,
        sandbox=sandbox,
        with_window=not no_window,
    )


@group.command("open")
@click.argument("name", required=False)
@click.option("--all", "all_", is_flag=True, help="Every worktree; skip one whose folder is gone.")
@_PROMPT
@_PROMPT_FILE
@_SWITCH
@_NO_SWITCH
@_SANDBOX
def open_(
    name: str | None,
    all_: bool,
    text: str | None,
    file: Path | None,
    switch: bool,
    no_switch: bool,
    sandbox: bool | None,
) -> None:
    """Open a worktree's window, continuing its conversation with its saved harness.

    Without NAME: the only worktree, or a picker. A worktree that has a window keeps it,
    and the prompt is not sent.
    """
    from dotcli.wt.start import Prompt
    from dotcli.wt.start import open_ as start_open

    start_open(
        name,
        all_=all_,
        prompt=Prompt(text, file),
        switch=switch and not no_switch,
        sandbox=sandbox,
    )


@group.command()
@click.argument("names", nargs=-1)
@click.option("-y", "--yes", is_flag=True, help="Do not ask (--discard always asks).")
@click.option("--merged", is_flag=True, help="Only work that is in the default branch.")
@click.option("--park", is_flag=True, help="Push the branch to origin first.")
@click.option("--discard", is_flag=True, help="Drop commits found nowhere else; always asks.")
@click.option("--here", is_flag=True, help="Close the worktree this shell is in.")
@click.option("--detached", nargs=2, type=click.Path(path_type=Path), hidden=True)
@click.option("--window", hidden=True)
def close(
    names: tuple[str, ...],
    yes: bool,
    merged: bool,
    park: bool,
    discard: bool,
    here: bool,
    detached: tuple[Path, Path] | None,
    window: str | None,
) -> None:
    """Close finished sessions: kill the window, remove the worktree, delete the branch,
    and hand its claims on. Without NAMEs, a picker; a report and one confirmation first.

    Allowed when the commits also live on another branch, on origin, or in a merged pull
    request. --here closes the session this shell is in: the checks run now, the removal
    from a detached job that logs to the project's state dir (close-<folder>.log).
    """
    from dotcli.core import git
    from dotcli.projects.project import Project
    from dotcli.wt import close as closing

    modes = [m for m, on in (("merged", merged), ("park", park), ("discard", discard)) if on]
    if len(modes) > 1:
        raise DotError("close: use one of --merged, --park and --discard", USAGE)
    mode = modes[0] if modes else None
    git.require_merge_tree()
    project = Project.detect()
    if detached:
        closing.detached(project, detached[0], detached[1], mode=mode, window=window)
    elif here:
        if names:
            raise DotError("close: --here takes no name", USAGE)
        closing.here(project, mode=mode, yes=yes)
    else:
        closing.close(project, names, mode=mode, yes=yes)


@group.command(context_settings=_ARGS)
@click.argument("words", nargs=-1)
@click.option("--k9s", is_flag=True, help="Add k9s below the editor.")
@click.option(
    "-t", "--tool", help="The agent command (default: the project's harness, else AI_TOOL)."
)
@_PROMPT
@_PROMPT_FILE
@_SANDBOX
def layout(
    words: tuple[str, ...],
    k9s: bool,
    tool: str | None,
    text: str | None,
    file: Path | None,
    sandbox: bool | None,
) -> None:
    """Lay out the calling tmux pane: the agent, a shell below it, and nvim with LazyGit
    on the right. WORDS are the prompt."""
    from dotcli.wt.start import Prompt
    from dotcli.wt.start import layout as start_layout

    start_layout(tool, Prompt(" ".join(words) if words else text, file), k9s=k9s, sandbox=sandbox)


@group.command("session-name", hidden=True)
@click.argument("folder", type=click.Path(file_okay=False, path_type=Path))
def session_name(folder: Path) -> None:
    """The tmux session name a project folder's windows go in."""
    from dotcli.core import ui
    from dotcli.wt import window

    ui.out(window.project_session(folder))
