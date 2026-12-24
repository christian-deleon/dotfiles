"""Close finished sessions: kill the window, remove the worktree, delete the branch, and
hand the worktree's claims on.

A worktree closes when its commits also live somewhere else: the default branch, another
branch, origin, or a merged request on origin's forge. ``merged`` allows only the default
branch, ``park`` pushes the branch to origin first, ``discard`` drops commits found
nowhere else after asking, even with -y. Other branches the worktree had checked out go
too, under the same rule.
"""

from __future__ import annotations

import contextlib
import os
import re
import shlex
import sys
import time
from collections.abc import Sequence
from pathlib import Path

from dotcli.core import fs, git, paths, proc, tmux, ui
from dotcli.core.errors import DotError, Exit
from dotcli.projects.project import Project
from dotcli.wt import forge, roster
from dotcli.wt.roster import Entry

_SHOWN_FILES = 3
_SHOWN_COMMITS = 10
_DETACHED_DELAY = 2


def _git(*args: str | Path, cwd: Path) -> str | None:
    done = proc.capture(
        ["git", *args], cwd=cwd, env=git.safe_env(), check=False, stderr=True, errors="replace"
    )
    return done.stdout.rstrip("\n") if done.returncode == 0 else None


def _verify(ref: str, cwd: Path) -> str | None:
    return _git("rev-parse", "-q", "--verify", f"{ref}^{{commit}}", cwd=cwd) or None


def _integrated(head: str, ref: str, cwd: Path) -> bool:
    return git.integration(head, ref, cwd).reason is not None


def work_home(
    head: str, branch: str | None, default: str, *, only_default: bool, cwd: Path
) -> str | None:
    """Where commit ``head`` already lives outside ``branch``, as a short ref name.

    The default branch wins, then any other branch or remote branch holding it; squash
    merges count against local branches, their origin copies, and merged forge requests
    whose head covers ``head``. With ``only_default``, only the default branch counts.
    """
    local = _verify(f"refs/heads/{default}", cwd)
    remote = _verify(f"refs/remotes/origin/{default}", cwd)
    if local and _integrated(head, f"refs/heads/{default}", cwd):
        return default
    if remote and remote != local and _integrated(head, f"refs/remotes/origin/{default}", cwd):
        return f"origin/{default}"
    if only_default:
        return forge.merged_home(head, branch, default, only_default=True, cwd=cwd)
    holding = _git(
        "for-each-ref",
        "--contains",
        head,
        "--format=%(refname)",
        "refs/heads",
        "refs/remotes",
        cwd=cwd,
    )
    for ref in (holding or "").split("\n"):
        if not ref or ref == f"refs/heads/{branch}":
            continue
        if not (ref.startswith("refs/remotes/") and ref.endswith("/HEAD")):
            return ref.removeprefix("refs/heads/").removeprefix("refs/remotes/")
    for ref in (_git("for-each-ref", "--format=%(refname)", "refs/heads", cwd=cwd) or "").split():
        if ref in (f"refs/heads/{branch}", f"refs/heads/{default}"):
            continue
        name = ref.removeprefix("refs/heads/")
        local = _verify(ref, cwd)
        remote = _verify(f"refs/remotes/origin/{name}", cwd)
        if local and _integrated(head, ref, cwd):
            return name
        if remote and remote != local and _integrated(head, f"refs/remotes/origin/{name}", cwd):
            return f"origin/{name}"
    return forge.merged_home(head, branch, default, only_default=False, cwd=cwd)


def _not_elsewhere(head: str, branch: str | None) -> list[str]:
    """Revision arguments for the commits reachable from ``head`` and from no branch or
    remote branch except ``branch``: the ones closing would delete."""
    skip = [f"--exclude={branch}"] if branch else []
    return [head, "--not", *skip, "--branches", "--remotes"]


def lost_count(head: str, branch: str | None, cwd: Path) -> int:
    counted = _git("rev-list", "--count", *_not_elsewhere(head, branch), cwd=cwd)
    return int(counted) if counted and counted.isdigit() else 0


def _head(entry: Entry) -> str:
    return _git("-C", entry.path, "rev-parse", "HEAD", cwd=entry.path) or ""


def blockers(entry: Entry, mode: str | None, cwd: Path, default: str | None) -> list[str]:
    """Why the worktree cannot close in ``mode`` (None, merged, park or discard); none
    means it can. Reads only."""
    path, branch = entry.path, entry.branch
    if not path.is_dir():
        return [f"{path} is gone; git worktree prune clears its entry"]
    out: list[str] = []
    if any(t.locked and t.path == path for t in git.worktrees(cwd)):
        out.append("worktree is locked (git worktree unlock)")
    status = _git("-C", path, "status", "--porcelain", cwd=cwd)
    if status is None:
        return [*out, "cannot read the git status"]
    if status:
        lines = status.split("\n")
        files = ", ".join(line[3:] for line in lines[:_SHOWN_FILES])
        more = ", ..." if len(lines) > _SHOWN_FILES else ""
        out.append(f"uncommitted changes: {len(lines)} file(s) ({files}{more})")
    if entry.operation:
        out.append(f"in the middle of a {entry.operation}")
    if default is None:
        return [*out, "cannot tell the default branch"]
    head = _head(entry)
    match mode:
        case "discard":
            pass
        case "park":
            if branch is None:
                out.append("no branch to push; name one (git switch -c <branch>) first")
            elif branch == default:
                out.append(f"{default} is the default branch; --park never pushes it")
            elif _git("remote", "get-url", "origin", cwd=cwd) is None:
                out.append("no origin remote to push to")
        case _:
            merged = mode == "merged"
            if work_home(head, branch, default, only_default=merged, cwd=cwd) is None:
                if merged:
                    ahead = _git(
                        "rev-list", "--count", head, "--not", f"refs/heads/{default}", cwd=cwd
                    )
                    out.append(
                        f"not merged into {default} or origin/{default} ({ahead or '?'} commit(s) "
                        "ahead)"
                    )
                else:
                    out.append(
                        f"{lost_count(head, branch, cwd)} commit(s) exist only here, not in "
                        f"{default}, another branch, or origin; --park pushes them, --discard "
                        "drops them"
                    )
            elif branch is None and _git(
                "rev-list", "-n", "1", head, "--not", "--branches", "--remotes", cwd=cwd
            ):
                out.append("commits on no branch; name one (git switch -c <branch>) first")
    return out


def note(entry: Entry, mode: str | None, cwd: Path, default: str) -> str:
    """What follows "ok": where the work lives, that it is pushed first, or how many
    commits are dropped."""
    head = _head(entry)
    text = ""
    match mode:
        case "park":
            text = f" (pushes to origin/{entry.branch} first)"
        case "discard":
            count = lost_count(head, entry.branch, cwd)
            if count:
                text = f" (discards {count} commit(s))"
            elif home := work_home(head, entry.branch, default, only_default=False, cwd=cwd):
                text = f" (nothing to discard; in {home})"
        case _:
            home = work_home(head, entry.branch, default, only_default=mode == "merged", cwd=cwd)
            if home:
                text = f" (in {home})"
    if entry.session and entry.session.state == "working":
        text += " (its session is working)"
    return text


def _print_lost(entry: Entry, cwd: Path) -> None:
    listed = _git("log", "--format=%h %s", *_not_elsewhere(_head(entry), entry.branch), cwd=cwd)
    lines = [line for line in (listed or "").split("\n") if line]
    for line in lines[:_SHOWN_COMMITS]:
        ui.out(f"    {line}")
    if len(lines) > _SHOWN_COMMITS:
        ui.out(f"    ... and {len(lines) - _SHOWN_COMMITS} more")


def _park(entry: Entry) -> bool:
    branch = entry.branch or ""
    failed = proc.run(
        [
            "git",
            "-C",
            entry.path,
            "push",
            "--quiet",
            "--set-upstream",
            "origin",
            f"refs/heads/{branch}:refs/heads/{branch}",
        ],
        check=False,
    )
    if failed:
        ui.warn(f"close: pushing {branch} to origin failed; nothing closed")
        return False
    ui.out(f"pushed {branch} to origin")
    return True


def _ask(question: str, *, needs: str) -> bool:
    if not sys.stdin.isatty():
        raise DotError(needs)
    return ui.confirm(question)


def _confirm_discard(count: int, worktrees: int) -> bool:
    """Always asked, even with -y."""
    return _ask(
        f"Discard {count} commit(s) for good and close {worktrees} worktree(s)?",
        needs="close: --discard needs a terminal to confirm",
    )


def _windows_of(entry: Entry) -> set[str]:
    # ``tmux info`` exits 1 on tmux 3.5 when the server has sessions but no attached
    # client, which is the usual state of a detached worktree window. ``list-panes``
    # is what actually says whether those windows exist.
    rows = tmux.panes(("#{@ai_wt}", "#{window_id}"))
    if not rows:
        found: set[str] = set()
    else:
        found = {row[1] for row in rows if len(row) == 2 and row[0] == str(entry.path)}
    if entry.session:
        window = tmux.output("display-message", "-p", "-t", entry.session.pane, "#{window_id}")
        if window:
            found.add(window)
    return found


def _hand_on(project: Project, entry: Entry) -> list[str]:
    """Free what the last worktree holds and drop its queued requests while it still
    exists: once it is gone the ledger can no longer be checked against any worktree.
    Any other worktree's claims are dropped by the gc after its removal."""
    from dotcli.agent.claims import Claims

    entries = roster.load(project, fast=True)
    lines = Claims(project).free(
        str(entry.path),
        entry.label,
        (),
        all=True,
        live=roster.live(entries),
        labels=roster.labels(project),
    )
    return [line for line in lines if line != "nothing to free"]


def _gc(project: Project) -> list[str]:
    from dotcli.agent.claims import Claims

    if not git.worktrees(project.here):
        return []
    entries = roster.load(project, fast=True)
    return Claims(project).gc(live=roster.live(entries), labels=roster.labels(project))


def _visited(path: Path) -> list[str]:
    """Names the worktree's HEAD has moved between, from its reflog; some are commits or
    branches that no longer exist. The reflog goes with the worktree."""
    subjects = _git("-C", path, "log", "-g", "--format=%gs", "HEAD", cwd=path) or ""
    moves = re.findall(r"^checkout: moving from (\S+) to (\S+)$", subjects, re.MULTILINE)
    return sorted({name for move in moves for name in move})


def _delete_branch(name: str, cwd: Path) -> str | None:
    short = _git("rev-parse", "--short", f"refs/heads/{name}", cwd=cwd)
    if not proc.ok(["git", "branch", "-D", "--quiet", name], cwd=cwd):
        return None
    return f"deleted branch {name}, was {short}"


def _drop_earlier(names: Sequence[str], default: str, mode: str | None, cwd: Path) -> list[str]:
    """Delete the branches a closed worktree used before its last one, under the same rule
    as that one: the work must live elsewhere. ``discard`` never reaches them."""
    out: list[str] = []
    for name in names:
        head = _verify(f"refs/heads/{name}", cwd)
        if name == default or head is None:
            continue
        if held := next((t for t in git.worktrees(cwd) if t.branch == name), None):
            out.append(f"kept branch {name}: checked out in {held.path.name}")
        elif work_home(head, name, default, only_default=mode == "merged", cwd=cwd) is None:
            why = (
                f"not merged into {default}"
                if mode == "merged"
                else f"{lost_count(head, name, cwd)} commit(s) exist only there"
            )
            out.append(f"kept branch {name}: {why}")
        else:
            out.append(_delete_branch(name, cwd) or f"kept branch {name}: git would not delete it")
    return out


def apply(
    project: Project, entry: Entry, *, mode: str | None = None, keep_window: str | None = None
) -> None:
    """Close one worktree: its windows (but ``keep_window``, which the caller kills
    later), its claims, the worktree, its branch, and the other branches it used."""
    label = entry.label
    cwd = project.here
    default = project.default_branch()
    if default is None:
        raise DotError("close: cannot tell the default branch")
    if fs.canonical(project.top or project.root) == entry.path:
        raise DotError(
            "close: run it from another worktree, not the one being closed (wtx closes the one "
            "you are in)"
        )
    caller = os.environ.get("TMUX_PANE")
    own = tmux.output("display-message", "-p", "-t", caller, "#{window_id}") if caller else None
    windows = _windows_of(entry)
    if own and own in windows:
        raise DotError(
            f"close: this window belongs to {label}; run it from another window (wtx closes "
            "the one you are in)"
        )
    for window in sorted(windows - {keep_window}):
        tmux.run("kill-window", "-t", window)
    last = [fs.canonical(t.path) for t in git.worktrees(cwd)] == [entry.path]
    handed: list[str] = []
    if last:
        try:
            handed = _hand_on(project, entry)
        except DotError as err:
            ui.warn(f"claims of {label} not handed over ({err.message}); run dot agent claim gc")
    earlier = [name for name in _visited(entry.path) if name != entry.branch]
    if proc.run(
        ["git", f"--git-dir={project.common_dir}", "worktree", "remove", entry.path], check=False
    ):
        kept = "the worktree remains" if last else "the worktree and its claims remain"
        raise DotError(
            f"close: git worktree remove failed; the window is closed but {kept} "
            f"(dot wt open {label})"
        )
    branches: list[str] = []
    if entry.branch and entry.branch != default and (gone := _delete_branch(entry.branch, cwd)):
        branches.append(gone)
    branches += _drop_earlier(earlier, default, mode, cwd)
    try:
        handed += _gc(project)
    except DotError:
        ui.warn("claims not handed over yet; run dot agent claim gc")
    for line in handed:
        ui.out(line)
    summary = f" ({'; '.join(branches)})" if branches else ""
    ui.out(f"closed {label}{summary}")


def _refused(label: str, reasons: Sequence[str]) -> None:
    ui.info(f"{label}: refused")
    for reason in reasons:
        ui.info(f"  {reason}")


def close(project: Project, names: Sequence[str], *, mode: str | None, yes: bool) -> None:
    """Close the named worktrees, or those picked: a report and one confirmation first."""
    entries = roster.load(project)
    cwd = project.here
    default = project.default_branch()
    picked = not names
    if picked:
        targets = _pick(entries, mode, cwd, default)
        if not targets:
            return
    else:
        targets = [roster.resolve(entries, name, "close") for name in names]
    ok: list[Entry] = []
    lost = 0
    for entry in targets:
        reasons = blockers(entry, mode, cwd, default)
        if reasons or default is None:
            _refused(entry.label, reasons)
            continue
        ui.out(f"{entry.label}: ok{note(entry, mode, cwd, default)}")
        if mode == "discard":
            _print_lost(entry, cwd)
            lost += lost_count(_head(entry), entry.branch, cwd)
        ok.append(entry)
    if not ok:
        raise Exit(1)
    if lost:
        go = _confirm_discard(lost, len(ok))
    elif (picked or len(targets) > 1) and not yes:
        go = _ask(
            f"Close {len(ok)} worktree(s)?",
            needs="close: several worktrees need -y when there is no terminal",
        )
    else:
        go = True
    if not go:
        ui.out("nothing closed")
        return
    failed = False
    for entry in ok:
        if mode == "park" and not _park(entry):
            failed = True
            continue
        try:
            apply(project, entry, mode=mode)
        except DotError as err:
            ui.warn(err.message)
            failed = True
    if failed or len(ok) != len(targets):
        raise Exit(1)


def _pick(
    entries: Sequence[Entry], mode: str | None, cwd: Path, default: str | None
) -> list[Entry]:
    """Pick worktrees to close; refused ones show why and cannot be picked, and each
    previews its git status and recent commits."""
    if not ui.interactive():
        raise DotError("close: name the branch or folder (a picker needs a terminal)")
    here = git.toplevel(Path.cwd())
    listed = sorted(entries, key=lambda e: (e.branch or "~", e.name))
    rows: list[str] = []
    refused: set[int] = set()
    previews: list[str] = []
    for i, entry in enumerate(listed):
        state = entry.session.state if entry.session else "no session"
        reasons = (
            ["you are in it; wtx closes it"]
            if entry.path == here
            else blockers(entry, mode, cwd, default)
        )
        if reasons:
            refused.add(i)
        verdict = f"refused: {'; '.join(reasons)}" if reasons else "can close"
        rows.append(f"{entry.branch or '(no branch)'}  {entry.name}  {state}  {verdict}")
        path = shlex.quote(str(entry.path))
        previews.append(f"git -C {path} status -sb; echo; git -C {path} log --oneline -8")
    chosen = ui.pick_many("Close:", rows, refused=refused, previews=previews)
    return [listed[i] for i in chosen or []]


# ─── --here ───────────────────────────────────────────────────────────────────


def here(project: Project, *, mode: str | None, yes: bool) -> None:
    """Close the worktree this shell is in. The checks run now; the removal runs from a
    detached tmux job, which kills this window last. When this is the session's only
    window, a shell window in the project folder opens first so the session stays."""
    pane = os.environ.get("TMUX_PANE")
    if not (pane and os.environ.get("TMUX")):
        raise DotError("close --here: run it inside tmux")
    if project.top is None:
        raise DotError("run this inside a session folder, not at the project root")
    entries = roster.load(project)
    entry = roster.resolve(entries, str(Path(os.path.realpath(project.top))), "close")
    cwd = project.here
    reasons = blockers(entry, mode, cwd, project.default_branch())
    if reasons:
        ui.info(f"dot: cannot close {entry.name}:")
        for reason in reasons:
            ui.info(f"  {reason}")
        raise Exit(1)
    if not yes and mode != "discard":
        question = f"Close {entry.name} ({entry.branch or 'detached'})?"
        if not _ask(question, needs="close --here: needs a terminal to confirm; pass -y"):
            ui.out("nothing closed")
            return
    later: list[str] = []
    if mode == "park" and not _park(entry):
        raise Exit(1)
    if mode == "discard":
        count = lost_count(_head(entry), entry.branch, cwd)
        if count:
            _print_lost(entry, cwd)
            if not _confirm_discard(count, 1):
                ui.out("nothing closed")
                return
        later = ["--discard"]
    elif mode == "merged":
        later = ["--merged"]
    own = tmux.output("display-message", "-p", "-t", pane, "#{window_id}")
    session = tmux.output("display-message", "-p", "-t", pane, "#{session_id}")
    if not own or not session:
        raise DotError("close --here: cannot read this window")
    dest = None
    for line in (
        tmux.output("list-windows", "-t", session, "-F", "#{window_id} #{window_last_flag}") or ""
    ).split("\n"):
        window, _, last = line.partition(" ")
        if not window or window == own:
            continue
        if last == "1":
            dest = window
            break
        dest = dest or window
    if dest is None:
        dest = tmux.output(
            "new-window",
            "-d",
            "-t",
            f"{session}:",
            "-P",
            "-F",
            "#{window_id}",
            "-c",
            str(project.root),
        )
        if not dest:
            raise DotError(f"close --here: cannot open a window in {project.root}")
    tmux.run("select-window", "-t", dest)
    tmux.set_option(own, "@wt_closing", "1")
    log = project.state_dir() / f"close-{entry.name}.log"
    dot = paths.dotfiles_dir() / "bin/dot"
    job = [
        str(dot),
        "wt",
        "close",
        *later,
        "--detached",
        str(entry.path),
        str(log),
        "--window",
        own,
    ]
    tmux.run("run-shell", "-b", f"cd {shlex.quote(str(project.root))} && {shlex.join(job)}")
    ui.out(f"closing {entry.name} in a moment; result in {log}")


def _kill_keeping_session(window: str, root: Path) -> None:
    """Kill ``window``, first opening a shell window when it is the session's last one:
    an empty session detaches its client. One tmux command, so two closes finishing
    together cannot both pass the check."""
    session = tmux.output("display-message", "-p", "-t", window, "#{session_id}")
    if not session:
        return
    tmux.run(
        "if-shell",
        "-F",
        "-t",
        window,
        "#{==:#{session_windows},1}",
        f"new-window -d -t '{session}:' -c {shlex.quote(str(root))}",
        ";",
        "kill-window",
        "-t",
        window,
    )


def detached(
    project: Project, path: Path, log: Path, *, mode: str | None, window: str | None
) -> None:
    """The second half of --here, run from the project root once the window is no longer
    in front. Everything it prints goes to ``log``."""
    time.sleep(_DETACHED_DELAY)
    out = log.open("w")
    os.dup2(out.fileno(), 1)
    os.dup2(out.fileno(), 2)
    try:
        _detached(project, path, log, mode=mode, window=window)
    finally:
        if window:
            # A window that stays open must count again for a lone-shell check.
            tmux.unset_option(window, "@wt_closing")


def _detached(
    project: Project, path: Path, log: Path, *, mode: str | None, window: str | None
) -> None:
    entry = roster.resolve(roster.load(project), str(path), "close")
    reasons = blockers(entry, mode, project.here, project.default_branch())
    if reasons:
        message = f"cannot close {path.name}: {'; '.join(reasons)}"
        ui.out(message)
        tmux.run("display-message", f"dot: {message}")
        raise Exit(1)
    try:
        apply(project, entry, mode=mode, keep_window=window)
    except DotError as err:
        ui.out(f"dot: {err.message}")
        tmux.run("display-message", f"dot: close of {path.name} failed; see {log}")
        raise Exit(1) from None
    sys.stdout.flush()
    with contextlib.suppress(OSError):
        last = log.read_text().rstrip("\n").rpartition("\n")[2]
        tmux.run("display-message", f"dot: {last}")
    if window:
        _kill_keeping_session(window, project.root)
