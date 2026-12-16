"""Bring worktrees on top of the default branch."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from dotcli.core import fs, git, proc, tmux, ui
from dotcli.core.errors import USAGE, DotError, Exit
from dotcli.projects.project import Project
from dotcli.wt import roster
from dotcli.wt.roster import Entry

_SHOWN = 10
_BUSY = {
    "working": "its agent is working",
    "starting": "its agent is starting",
    "blocked": "its agent is waiting on a question",
    "unknown": "its agent is running and its state is unknown",
}


@dataclass(frozen=True)
class Result:
    code: int
    """0 on top, 1 failed, 2 skipped."""
    moved: str | None = None
    """What happened when the worktree moved."""


def _git(*args: str | Path, cwd: Path | None = None) -> str:
    done = proc.capture(["git", *args], cwd=cwd, env=git.safe_env(), check=False, stderr=True)
    return done.stdout.rstrip("\n")


def _skip(label: str, why: str) -> Result:
    ui.out(f"{label}: skipped, {why}")
    return Result(2)


def _incoming(head: str, base: str, onto: str, cwd: Path) -> None:
    """What the move brought in: the commits on ``base`` that ``head`` lacked and the
    files they changed, capped."""
    count = int(_git("rev-list", "--count", f"{head}..{base}", cwd=cwd) or 0)
    if not count:
        return
    ui.out(f"  {count} new commit(s) from {onto}:")
    log = _git(
        "log", "--no-decorate", "--format=    %h %s", "-n", str(_SHOWN), f"{head}..{base}", cwd=cwd
    )
    ui.out(log)
    if count > _SHOWN:
        ui.out(f"    ... and {count - _SHOWN} more")
    files = [f for f in _git("diff", "--name-only", f"{head}...{base}", cwd=cwd).split("\n") if f]
    if not files:
        return
    ui.out(f"  {len(files)} file(s) changed by them:")
    status = _git("diff", "--name-status", f"{head}...{base}", cwd=cwd).split("\n")
    for line in status[:_SHOWN]:
        ui.out(f"    {line}")
    if len(files) > _SHOWN:
        ui.out(f"    ... and {len(files) - _SHOWN} more")


def rebase_one(entry: Entry, default: str, base: str, here: Path | None, cwd: Path) -> Result:
    """Bring ``entry`` on top of ``base``, the ref the default branch resolves to; ``here``
    is the calling worktree, whose own agent may be running this. Prints one line, then
    what came in."""
    onto = base.removeprefix("refs/heads/").removeprefix("refs/remotes/")
    label, path = entry.label, entry.path
    if not path.is_dir():
        return _skip(label, "folder is gone")
    if entry.operation:
        return _skip(label, f"in the middle of a {entry.operation}")
    if entry.dirty:
        return _skip(label, "uncommitted changes")
    if entry.dirty is None:
        return _skip(label, "cannot read its git status")
    session = entry.session
    if path != here and session and session.running and session.state in _BUSY:
        return _skip(label, _BUSY[session.state])
    head = _git("-C", path, "rev-parse", "HEAD")
    if proc.ok(["git", "merge-base", "--is-ancestor", base, head], cwd=cwd):
        ui.out(f"{label}: already on top of {onto}")
        return Result(0)
    count = int(_git("rev-list", "--count", f"{base}..{head}", cwd=cwd) or 0)
    if entry.branch is None:
        if count:
            return _skip(label, f"detached with {count} commit(s) of its own; name a branch first")
        if proc.run(["git", "-C", path, "switch", "--quiet", "--detach", base], check=False):
            return Result(1)
        moved = f"moved to the latest {onto}"
    elif entry.branch == default:
        if count:
            return _skip(label, f"{count} commit(s) not on {onto}; left for you to sort out")
        if proc.run(["git", "-C", path, "merge", "--quiet", "--ff-only", base], check=False):
            return Result(1)
        moved = f"fast-forwarded to {onto}"
    elif proc.ok(["git", "-C", path, "rebase", "--quiet", base]):
        moved = f"rebased {count} commit(s) onto {onto}"
    else:
        files = _git("-C", path, "diff", "--name-only", "--diff-filter=U").split("\n")
        conflicts = ", ".join(f for f in files if f)
        gitdir = git.git_dir_of(path)
        if gitdir and git.operation(gitdir) == "rebase":
            proc.run(["git", "-C", path, "rebase", "--abort"], check=False)
        ui.out(
            f"{label}: rebase failed{f', conflicts in {conflicts}' if conflicts else ''}; "
            "left as it was"
        )
        return Result(1)
    before = _git("rev-parse", "--short", head, cwd=cwd)
    after = _git("-C", path, "rev-parse", "--short", "HEAD")
    ui.out(f"{label}: {moved} (HEAD {before} -> {after})")
    _incoming(head, base, onto, cwd)
    return Result(0, moved)


def _notify(project: Project, entry: Entry, moved: str) -> None:
    """Tell the entry's agent session that its worktree moved."""
    from dotcli.agent.send import deliver, header

    short = _git("-C", entry.path, "rev-parse", "--short", "HEAD")
    body = (
        f"{header(project)}\ndot wt rebase {moved} in this worktree; HEAD is now {short}. "
        "Files you read before this may have changed: read them again before you edit them."
    )
    line, _ = deliver(entry, body)
    ui.out(f"  notify {line}")


def rebase(project: Project, names: Sequence[str], *, all_: bool, notify: bool) -> None:
    """Fetch origin, bring the local default branch up to date, then rebase this worktree
    (or the named ones, or all) onto it."""
    if all_ and names:
        raise DotError("rebase: give --all or names, not both", USAGE)
    if notify and not tmux.installed():
        raise DotError("tmux is required")
    cwd = project.here
    git.fetch_origin(cwd)
    default = project.default_branch()
    if not default:
        raise DotError("rebase: cannot tell the default branch (git remote set-head origin --auto)")
    base = git.sync_default(default, cwd)
    entries = roster.load(project)
    here = fs.canonical(project.top) if project.top else None
    if all_:
        targets = sorted(entries, key=lambda e: (e.branch or "~", e.name))
    elif names:
        targets = [roster.resolve(entries, name, "rebase") for name in names]
    else:
        if here is None:
            raise DotError(
                "rebase: name worktrees or pass --all when outside a session folder", USAGE
            )
        targets = [roster.resolve(entries, str(here), "rebase")]
    if not targets:
        raise DotError("rebase: this project has no worktrees")
    ok = skipped = failed = 0
    for entry in targets:
        result = rebase_one(entry, default, base, here, cwd)
        if (
            notify
            and result.code == 0
            and result.moved
            and entry.path != here
            and entry.session
            and entry.session.running
        ):
            _notify(project, entry, result.moved)
        if result.code == 0:
            ok += 1
        elif result.code == 2:
            skipped += 1
        else:
            failed += 1
    if len(targets) > 1:
        onto = base.removeprefix("refs/heads/").removeprefix("refs/remotes/")
        ui.out(f"{ok} on top of {onto}, {skipped} skipped, {failed} failed")
    if failed:
        raise Exit(1)
