"""``dot project``: the project this folder belongs to, and its private home in agent-files."""

from __future__ import annotations

import os
import shlex
import sys
from pathlib import Path

import click

from dotcli.core import proc, ui
from dotcli.core.errors import FAILURE, USAGE, DotError, Exit
from dotcli.main import DotGroup


@click.group(cls=DotGroup)
def group() -> None:
    """The project this folder is in: its default branch, profile, and private home.

    The project is the folder holding the shared git dir (a bare project's root) or a
    clone's top folder; its name keys agent-files/projects/<name>/, the private home
    (AGENTS.md, profile.md, harness, sandbox/). DOT_AGENT_FILES moves agent-files. Outside a git
    repository, the commands about this project exit 1 (status reports and exits 0).
    """


@group.command()
def show() -> None:
    """Show the project's name, root, layout, default branch, private home and profile."""
    from dotcli.projects.project import Project

    project = Project.detect()
    home = project.home
    found = project.profile()
    if found:
        profile = f"{found[0]} ({found[1]})"
    elif project.legacy_profile() is not None:
        profile = "a section of AGENTS.md (legacy)"
    else:
        profile = "none"
    rows = [
        ["name", project.name],
        ["root", str(project.root)],
        ["layout", "bare" if project.bare else "clone"],
        ["default branch", project.default_branch() or "(unknown)"],
        ["private home", str(home) if home.is_dir() else f"{home} (missing)"],
    ]
    for name in ("AGENTS.md", "profile.md", "sandbox/"):
        rows.append([f"  {name}", "present" if (home / name).exists() else "absent"])
    rows.append(["profile", profile])
    ui.out(ui.table(rows))


@group.command()
def edit() -> None:
    """Open the private home in $EDITOR (vim when unset).

    Creates nothing: exits 1 when the project has no private home (dot project init
    makes one), else with the editor's exit code.
    """
    from dotcli.projects.project import Project

    project = Project.detect()
    if not project.home.is_dir():
        raise DotError(f"{project.name} has no private home at {project.home} (dot project init)")
    editor = os.environ.get("EDITOR") or "vim"
    raise Exit(proc.run([*shlex.split(editor), project.home], check=False))


@group.command()
def init() -> None:
    """Give the project a private AGENTS.md and link it into every worktree.

    An untracked AGENTS.md (or CLAUDE.md) in this worktree moves into the private home;
    otherwise an empty one is created. Either is committed and pushed in agent-files.
    Exits 1 when a worktree has an AGENTS.md dot does not manage, such as a tracked one.
    """
    from dotcli.projects import overlay
    from dotcli.projects.project import Project

    overlay.init(Project.detect())


@group.command()
@click.argument("name", required=False)
def link(name: str | None) -> None:
    """Link agent-files/projects/NAME/AGENTS.md into every worktree of the project.

    NAME defaults to the project's name. A lone CLAUDE.md in the entry is renamed, and
    with no entry an untracked AGENTS.md or CLAUDE.md in this worktree moves in; either is
    committed in agent-files. The links are hidden by a block in .git/info/exclude.

    Without NAME (as wt new runs it), a missing entry or an AGENTS.md the project keeps
    itself is skipped with exit 0. With NAME, both exit 1.
    """
    from dotcli.projects import overlay
    from dotcli.projects.project import Project

    overlay.link(Project.detect(), name)


@group.command()
def unlink() -> None:
    """Remove the managed AGENTS.md links from every worktree and the exclude block."""
    from dotcli.projects import overlay
    from dotcli.projects.project import Project

    overlay.unlink(Project.detect())


@group.command()
def status() -> None:
    """Show each worktree's AGENTS.md and CLAUDE.md and the exclude block. Always exits 0."""
    from dotcli.projects import overlay
    from dotcli.projects.project import Project

    try:
        project = Project.detect()
    except DotError:
        ui.info("Not in a git repository — nothing to report")
        return
    for line in overlay.status(project):
        ui.out(line)


@group.command("list")
def list_() -> None:
    """List the projects in agent-files. Exits 1 when agent-files cannot be set up."""
    from dotcli.core import agentfiles
    from dotcli.projects import overlay

    root = agentfiles.ensure()
    ui.info("Available agent-files projects:")
    names = overlay.list_projects()
    for name in names:
        ui.out(f"  {name}")
    if not names:
        ui.info(f"  (none — add a directory in {root / 'projects'})")


@group.command()
def pull() -> None:
    """Fast-forward agent-files to its origin branch. Exits 1 when it cannot."""
    from dotcli.projects import overlay

    overlay.pull()


@group.command("harness")
@click.argument("name", metavar="[TOOL]", required=False)
@click.option(
    "--clear", is_flag=True, help="Drop the project's harness and use the machine default."
)
def harness_cmd(name: str | None, clear: bool) -> None:
    """Show or set the harness tav, wtc and wta launch in this project.

    Without TOOL, print the project's harness, or ``none`` when launches use AI_TOOL.
    TOOL is cca, gra, oca, aga or toa (or claude, grok, opencode, antigravity, topsoil).
    The setting lives in the private home and is committed in agent-files. A worktree
    that already saved a harness keeps that harness. Exits 64 for an unknown TOOL, for
    --clear with a TOOL, and 1 for a harness the active profile leaves out.
    """
    from dotcli.projects import harness as project_harness
    from dotcli.projects.project import Project

    if clear and name:
        raise DotError("harness: --clear takes no TOOL", USAGE)
    project = Project.detect()
    if clear:
        project_harness.clear(project)
        ui.info(f"{project.name}: harness cleared; launches use AI_TOOL")
        return
    if name:
        project_harness.set_(project, name)
        ui.info(f"{project.name}: harness {project_harness.read(project)}")
        return
    ui.out(project_harness.read(project) or "none")


@group.command()
@click.option("--path", "path_only", is_flag=True, help="Print where the profile file is.")
def profile(path_only: bool) -> None:
    """Print the project profile /onboard wrote.

    Looked up in this worktree's .agents/profile.md, then profile.md beside a linked
    AGENTS.md, then the private home's profile.md. A profile still kept as a
    "## Project profile" section of AGENTS.md is printed with a note (not for --path).
    Exits 1 when there is none.
    """
    from dotcli.projects.project import Project

    project = Project.detect()
    found = project.profile()
    if found:
        if path_only:
            ui.out(str(found[0]))
        else:
            sys.stdout.buffer.write(found[0].read_bytes())
            sys.stdout.buffer.flush()
        return
    legacy = None if path_only else project.legacy_profile()
    if legacy is None:
        raise Exit(FAILURE)
    sys.stdout.buffer.write(legacy)
    sys.stdout.buffer.flush()
    ui.warn("this profile is a section of AGENTS.md; /onboard moves it into its own file")


@group.command()
@click.option(
    "--refresh",
    is_flag=True,
    help="Fetch origin and fast-forward the local default branch to it first.",
)
def default(refresh: bool) -> None:
    """Print the default branch: origin's HEAD, else main or master, else HEAD.

    DOT_NO_FETCH skips the fetch. Exits 1 when it cannot tell.
    """
    from dotcli.core import git
    from dotcli.projects.project import Project

    project = Project.detect()
    if refresh:
        git.fetch_origin(project.here)
    branch = project.default_branch()
    if not branch:
        raise DotError("cannot tell the default branch (git remote set-head origin --auto)")
    if refresh:
        git.sync_default(branch, project.here)
    ui.out(branch)


@group.command()
def where() -> None:
    """Say how this session's folder is laid out, for an agent to read before assuming.

    Bare project or plain clone, which folder this is (main checkout, linked worktree or
    a bare root), its branch, how dot wt new makes a worktree with or without tmux, and
    whether dot recall covers it.
    """
    from dotcli.core import git
    from dotcli.projects.project import Project
    from dotcli.recall import config

    project = Project.detect()
    kind = "Bare project" if project.bare else "Plain clone"
    if project.top is None:
        folder = "its root, which has no checkout; work in one of its worktrees"
    else:
        name = git.branch(project.here)
        head = f"on branch {name}" if name else "on a detached HEAD"
        if project.linked:
            folder = f"a linked worktree of it, {project.here}, {head}"
        else:
            folder = f"its main checkout, {head}"
    ui.out(f"{kind} at {project.root}. This folder is {folder}.")
    parent = project.worktree_parent
    if os.environ.get("TMUX"):
        ui.out(f"In tmux: dot wt new <branch> makes a worktree in {parent} and opens its window.")
    else:
        ui.out(
            "No tmux: dot wt new --no-window <branch> makes a worktree in "
            f"{parent} and prints its path."
        )
    if config.ready(Path.cwd()):
        ui.out(
            "Recall is on: dot recall issue <n> briefs a ticket with what was filed later and may "
            'replace it; dot recall search "<question>" finds past tickets, conversations and '
            "commits by meaning."
        )


@group.command("dir")
def dir_() -> None:
    """Print the project's state directory (<git common dir>/orchestrate), creating it."""
    from dotcli.projects.project import Project

    ui.out(str(Project.detect().state_dir()))
