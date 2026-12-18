"""Start agent sessions: a new worktree with its window, a window for an existing one, or
the agent layout in the calling pane."""

from __future__ import annotations

import contextlib
import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from dotcli.ai import harness, tool
from dotcli.core import fs, git, proc, ui
from dotcli.core.errors import USAGE, DotError
from dotcli.projects.project import Project
from dotcli.wt import codename, launch, roster, window

_MODEL = re.compile(r"[A-Za-z0-9._:@/-]+(\[[A-Za-z0-9]+\])?")
_EFFORT = re.compile(r"[a-z]+")


@dataclass(frozen=True)
class Prompt:
    text: str | None = None
    file: Path | None = None

    def read(self) -> str | None:
        """The prompt text: the file's, else ``text``; None when empty."""
        if self.file is not None:
            try:
                return self.file.read_bytes().decode(errors="replace") or None
            except OSError:
                raise DotError(f"prompt file not found: {self.file}") from None
        return self.text or None


def _checked_out_in(branch: str, cwd: Path) -> Path | None:
    for tree in git.worktrees(cwd):
        if tree.branch == branch:
            return fs.canonical(tree.path)
    return None


def _add(folder: Path, branch: str | None, base: str | None, start: str, cwd: Path) -> bool:
    """Create the worktree in the reserved ``folder``: detached at ``start`` without a
    branch; an existing branch (fast-forwarded to origin's when that only moves it on);
    origin's branch, tracked; or a new branch from ``base`` or ``start``."""

    def git_ok(*args: str | Path) -> bool:
        return proc.run(["git", *args], cwd=cwd, check=False) == 0

    def exists(ref: str) -> bool:
        return proc.ok(["git", "show-ref", "--verify", "--quiet", ref], cwd=cwd, env=git.safe_env())

    if branch is None:
        return git_ok("worktree", "add", "--quiet", "--detach", folder, start)
    if exists(f"refs/heads/{branch}"):
        if base:
            ui.warn(f"{branch} already exists; ignoring base {base}")
        local = proc.output(
            ["git", "rev-parse", f"refs/heads/{branch}"], cwd=cwd, env=git.safe_env()
        )
        theirs = proc.capture(
            ["git", "rev-parse", "-q", "--verify", f"refs/remotes/origin/{branch}^{{commit}}"],
            cwd=cwd,
            env=git.safe_env(),
            check=False,
            stderr=True,
        ).stdout.strip()
        if (
            theirs
            and theirs != local
            and proc.ok(
                ["git", "merge-base", "--is-ancestor", local, theirs], cwd=cwd, env=git.safe_env()
            )
            and not git_ok(
                "fetch", "--quiet", ".", f"refs/remotes/origin/{branch}:refs/heads/{branch}"
            )
        ):
            ui.warn(f"could not fast-forward {branch} to origin/{branch}")
        return git_ok("worktree", "add", "--quiet", folder, branch)
    if exists(f"refs/remotes/origin/{branch}"):
        if base:
            ui.warn(f"origin/{branch} exists; ignoring base {base}")
        return git_ok(
            "worktree", "add", "--quiet", "--track", "-b", branch, folder, f"origin/{branch}"
        )
    return git_ok("worktree", "add", "--quiet", "--no-track", "-b", branch, folder, base or start)


def _choose_sandbox(worktree: Path, sandbox: bool | None) -> None:
    """Apply --sandbox (True) or --no-sandbox (False) to the worktree; None keeps its
    last choice."""
    if sandbox is None:
        return
    from dotcli.sb import config, state

    state.keep_on_host(worktree, not sandbox)
    if sandbox and not config.sandboxed(worktree):
        ui.warn(
            f"{worktree.name} has no sandbox (dot sb init, then dot sb up); its agent runs here"
        )


def _link_agent_files(worktree: Path) -> None:
    """``dot project link`` in the new worktree, as an implicit call that skips quietly."""
    from dotcli.projects import overlay

    try:
        overlay.link(Project.detect(worktree), None)
    except DotError as err:
        ui.warn(
            f"dot project link failed in {worktree} ({err.message}); the session starts "
            "without the project's agent files"
        )


def _worktree_parent(project: Project) -> Path:
    """Where a new codename folder goes.

    A bare project keeps worktrees beside ``.git``. A plain clone, which is what a
    desktop app opens, keeps them in a sibling ``<name>.worktrees`` directory so the
    clone's own checkout stays the branch it already has.
    """
    if project.bare:
        return project.root
    parent = project.root.parent / f"{project.root.name}.worktrees"
    parent.mkdir(exist_ok=True)
    return parent


def new(
    branch: str | None,
    base: str | None,
    *,
    job: str | None,
    model: str | None,
    effort: str | None,
    prompt: Prompt,
    switch: bool,
    sandbox: bool | None,
    with_window: bool,
) -> None:
    """Open a session in a new codename folder; without a branch, detached at the latest
    default branch."""
    if with_window:
        window.require()
    ai_tool = tool.current()
    name = harness.of_command(ai_tool[0])
    if job:
        if name is None:
            raise DotError(f"new: cannot tell the harness of AI_TOOL '{ai_tool[0]}' for -j")
        job_model, job_effort = launch.job(job, name)
        model, effort = model or job_model, effort or job_effort
    if (model and not _MODEL.fullmatch(model)) or (effort and not _EFFORT.fullmatch(effort)):
        raise DotError("new: bad --model or --effort value", USAGE)
    if branch and not proc.ok(["git", "check-ref-format", "--branch", branch]):
        raise DotError(f"new: '{branch}' is not a valid branch name", USAGE)
    project = Project.detect()
    text = prompt.read()
    here = with_window and switch and window.caller_free(project.root)
    cwd = project.here
    git.fetch_origin(cwd)
    default = project.default_branch()
    if not default:
        raise DotError("new: cannot tell the default branch (git remote set-head origin --auto)")
    start = git.sync_default(default, cwd)
    if job and branch == default:
        raise DotError(f"new: an agent spawn works on its own branch, not {default}")
    if name == "opencode":
        if model or effort:
            ui.warn(
                "OpenCode takes no per-session model or effort; it starts on its configured default"
            )
        model = effort = None

    other = _checked_out_in(branch, cwd) if branch else None
    if other is not None:
        if base:
            ui.warn(f"{branch} already exists; ignoring base {base}")
        ui.warn(f"{branch} is checked out in {other}; opening that")
        if job or model or effort:
            launch.save(other, name, model, effort)
        worktree = other
    else:
        worktree = codename.reserve(_worktree_parent(project), git_cwd=cwd)
        if not _add(worktree, branch, base, start, cwd):
            with contextlib.suppress(OSError):
                worktree.rmdir()
            raise DotError("new: could not create the worktree")
        if name or model or effort:
            launch.save(worktree, name, model, effort)
        _link_agent_files(worktree)
    _choose_sandbox(worktree, sandbox)
    if not with_window:
        if text:
            ui.warn("--no-window starts no agent; the prompt was not sent")
        ui.out(str(worktree))
        return
    opened = window.ensure(worktree, text, ai_tool=ai_tool, here=here)
    window.report(worktree, opened, switch=switch)


def open_(
    name: str | None, *, all_: bool, prompt: Prompt, switch: bool, sandbox: bool | None
) -> None:
    """Open a worktree's window, continuing its conversation with its saved harness."""
    window.require()
    if all_ and (name or prompt.text or prompt.file):
        raise DotError("open: --all takes no name or prompt", USAGE)
    ai_tool = tool.current()
    project = Project.detect()
    entries = roster.load(project, fast=True)
    if not entries:
        raise DotError("open: this project has no worktrees (wtc starts one)")
    if all_:
        _open_all(entries, ai_tool, switch=switch, sandbox=sandbox)
        return
    if name:
        worktree = roster.resolve(entries, name, "open").path
    elif len(entries) == 1:
        worktree = entries[0].path
    elif ui.interactive():
        listed = sorted(entries, key=lambda e: (e.branch or "~", e.name))
        rows = [f"{e.branch or '(no branch)'}  {e.name}" for e in listed]
        chosen = ui.pick("Worktree:", rows)
        if chosen is None:
            return
        worktree = listed[chosen].path
    else:
        raise DotError("open: name the branch or folder (a picker needs a terminal)")
    text = prompt.read()
    _choose_sandbox(worktree, sandbox)
    here = switch and window.caller_free(project.root)
    opened = window.ensure(worktree, text, ai_tool=ai_tool, here=here)
    window.report(worktree, opened, switch=switch)


def _open_all(
    entries: Sequence[roster.Entry],
    ai_tool: tuple[str, str],
    *,
    switch: bool,
    sandbox: bool | None,
) -> None:
    first: window.Opened | None = None
    for entry in sorted(entries, key=lambda e: (e.branch or "~", e.name)):
        if not entry.path.is_dir():
            ui.out(f"  skip    {entry.name} (folder is gone; git worktree prune drops it)")
            continue
        _choose_sandbox(entry.path, sandbox)
        opened = window.ensure(entry.path, None, ai_tool=ai_tool)
        first = first or opened
    if switch and first:
        window.goto(first.session, first.window)


def layout(tool_command: str | None, prompt: Prompt, *, k9s: bool, sandbox: bool | None) -> None:
    """Lay out the calling pane: agent, editor, shell."""
    pane = window.inside()
    if pane is None:
        raise DotError("layout: run it inside tmux")
    if window.runs_agent(pane):
        raise DotError("layout: an agent runs in this pane; laying it out would end it")
    command = tool_command or tool.current()[0]
    folder = Path.cwd()
    _choose_sandbox(git.toplevel(folder) or folder, sandbox)
    pane_file = window.write_prompt(prompt.read())
    window.lay_out(pane, folder, command, pane_file, k9s=k9s)
