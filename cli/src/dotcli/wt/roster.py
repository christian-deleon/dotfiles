"""The roster: every worktree of the project with its git state, its agent session, the
claims it holds and the harness settings saved for it. ``wt ls --json`` prints it, and
send, claims and rebase decide from it.

A session is the tmux pane for a worktree: one tagged ``@ai_wt`` for it, else an untagged
pane whose folder is inside it, where a harness runs or that a launch tagged ``@ai_tool``.
A pane running ``sbx exec … <export>/sbx/guest/launch <harness>`` counts as that harness.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dotcli.agent import claims as ledger
from dotcli.ai import harness
from dotcli.core import fs, git, proc, tmux
from dotcli.core.errors import DotError
from dotcli.projects.project import Project
from dotcli.sb import state
from dotcli.wt import launch
from dotcli.wt.launch import Launch

_PANE_FIELDS = (
    "#{pane_id}",
    "#{pane_pid}",
    "#{session_name}:#{window_name}",
    "#{@ai_tool}",
    "#{@ai_wt}",
    "#{@ai_state}",
    "#{@ai_state_at}",
    "#{pane_current_path}",
    "#{@ai_session}",
    "#{window_id}",
    "#{@ai_title}",
)
_UNMERGED = re.compile(r"\n(DD|AU|UD|UA|DU|AA|UU) ")
_WORK = re.compile(rb"\t(commit|rebase|merge|cherry-pick|am|revert)")
_WORK_SUBJECT = re.compile(r"^(commit|rebase|merge|cherry-pick|am|revert)", re.MULTILINE)
_SANDBOX_LAUNCH = "/sbx/guest/launch"
_PARENT_DEPTH = 8


@dataclass(frozen=True)
class Session:
    pane: str
    window: str
    tool: str | None
    state: str
    """starting, working, idle, blocked or exited as the hooks record it; unknown for a
    harness running in a pane no launch tagged; exited when no harness runs."""
    state_age: int | None
    auto_approve: bool | None
    running: bool
    opencode_session: str | None
    tagged: bool
    title: str | None


@dataclass(frozen=True)
class Entry:
    branch: str | None
    name: str
    path: Path
    detached: bool
    dirty: bool | None
    has_conflicts: bool
    ahead: int | None
    behind: int | None
    rebase_conflicts: bool
    integrated: str | None
    state: str | None
    fresh: bool | None
    operation: str | None
    default_branch: str | None
    claims: list[str]
    unacked_grants: list[str]
    queued: list[str]
    launch: Launch | None
    window_id: str | None
    session: Session | None

    @property
    def label(self) -> str:
        return self.branch or self.name


@dataclass(frozen=True)
class _Facts:
    path: Path
    head: str
    branch: str | None
    dirty: bool | None = None
    has_conflicts: bool = False
    operation: str | None = None
    ahead: int | None = None
    behind: int | None = None
    state: str | None = None
    integrated: str | None = None
    rebase_conflicts: bool = False
    fresh: bool | None = None


def _status(path: Path) -> str | None:
    done = proc.capture(
        ["git", "-C", path, "status", "--porcelain"],
        env={**git.safe_env(), "GIT_OPTIONAL_LOCKS": "0"},
        check=False,
        stderr=True,
        errors="replace",
    )
    return done.stdout if done.returncode == 0 else None


def _fresh(path: Path, gitdir: Path | None) -> bool:
    """No commit, rebase, merge, cherry-pick, am or revert in HEAD's reflog."""
    if gitdir is not None and (gitdir / "logs/HEAD").is_file():
        return _WORK.search((gitdir / "logs/HEAD").read_bytes()) is None
    log = proc.capture(
        ["git", "-C", path, "reflog", "show", "--format=%gs", "HEAD"],
        env=git.safe_env(),
        check=False,
        stderr=True,
        errors="replace",
    )
    return _WORK_SUBJECT.search(log.stdout if log.returncode == 0 else "") is None


def _facts(wt: git.Worktree, default_ref: str | None, cwd: Path) -> _Facts:
    path = fs.canonical(wt.path)
    facts = _Facts(path, wt.head, wt.branch)
    if not path.is_dir():
        return facts
    status = _status(path)
    dirty = None if status is None else bool(status)
    conflicts = status is not None and _UNMERGED.search("\n" + status) is not None
    gitdir = git.git_dir_of(path)
    op = git.operation(gitdir) if gitdir else None
    facts = _Facts(path, wt.head, wt.branch, dirty, conflicts, op)
    if not default_ref or not wt.head:
        return facts
    counts = proc.capture(
        ["git", "rev-list", "--left-right", "--count", f"{default_ref}...{wt.head}"],
        cwd=cwd,
        env=git.safe_env(),
        check=False,
        stderr=True,
    )
    if counts.returncode != 0:
        return facts
    behind, ahead = (int(n) for n in counts.stdout.split())
    merge = git.integration(wt.head, default_ref, cwd, ahead=ahead)
    if ahead == 0:
        state = "empty" if behind == 0 else "integrated"
    else:
        state = "integrated" if merge.reason else None
    return _Facts(
        path,
        wt.head,
        wt.branch,
        dirty,
        conflicts,
        op,
        ahead,
        behind,
        state,
        merge.reason,
        merge.conflicts,
        _fresh(path, gitdir) if ahead == 0 else False,
    )


@dataclass(frozen=True)
class _Proc:
    tool: str
    args: str


@dataclass(frozen=True)
class _Pane:
    pane: str
    pid: str
    window: str
    tag_tool: str
    tag_wt: str
    state: str
    state_at: str
    cwd: str
    oc_session: str
    window_id: str
    title: str
    proc: _Proc | None


def _sandboxed(args: str) -> str | None:
    """The harness ``sbx exec … <export>/sbx/guest/launch <harness>`` runs; None for a
    shell or command (``dot sb sh``, ``dot sb exec``), which is no agent session."""
    words = args.split()
    for i, word in enumerate(words[:-1]):
        if word.endswith(_SANDBOX_LAUNCH):
            found = harness.normalize(words[i + 1])
            return harness.binary(found) if found else None
    return None


def _harness_procs(pane_pids: set[str]) -> dict[str, _Proc]:
    """The harness running under each pane, by pane pid: the one fewest parents up."""
    listed = proc.capture(
        # -ww: without it ps stops the command at the terminal width, so a narrow
        # CI log hides the flags that say a harness is auto-approving.
        ["ps", "-ww", "-e", "-o", "pid=,ppid=,ucomm=,args="],
        check=False,
        errors="replace",
    ).stdout
    parents: dict[str, str] = {}
    running: list[tuple[str, _Proc]] = []
    for line in listed.splitlines():
        words = line.split()
        if len(words) < 3:
            continue
        pid, parent, comm = words[:3]
        args = " ".join(words[3:])
        parents[pid] = parent
        tool = harness.process(comm)
        if tool is None and comm.rpartition("/")[2] == "sbx":
            tool = _sandboxed(args)
        if tool:
            running.append((pid, _Proc(tool, args)))
    best: dict[str, tuple[int, int, _Proc]] = {}
    for pid, found in running:
        cur = pid
        for depth in range(_PARENT_DEPTH):
            if cur in ("", "1"):
                break
            if cur in pane_pids:
                rank = (depth, int(pid), found)
                if cur not in best or rank[:2] < best[cur][:2]:
                    best[cur] = rank
                break
            cur = parents.get(cur, "")
    return {pane: rank[2] for pane, rank in best.items()}


def _panes() -> list[_Pane]:
    rows = tmux.panes(_PANE_FIELDS)
    if not rows:
        return []
    rows = [[*row, *[""] * (len(_PANE_FIELDS) - len(row))] for row in rows]
    procs = _harness_procs({row[1] for row in rows})
    return [_Pane(*row[:10], "\t".join(row[10:]), procs.get(row[1])) for row in rows]


def runs_harness(pane_pid: str) -> bool:
    """Whether a harness runs under the pane whose process is ``pane_pid``."""
    return bool(_harness_procs({pane_pid}))


def _first_windows(rows: list[tuple[str, str]]) -> dict[str, str]:
    """{worktree path: window id} from (``@ai_wt``, window id) rows; the first wins."""
    out: dict[str, str] = {}
    for wt, window in rows:
        if wt:
            out.setdefault(wt, window)
    return out


def windows() -> dict[str, str]:
    """{worktree path: window id} for the windows with a pane tagged for a worktree."""
    rows = tmux.panes(("#{window_id}", "#{@ai_wt}")) or []
    return _first_windows([(row[1], row[0]) for row in rows if len(row) == 2])


def _under(cwd: str, path: str) -> bool:
    return cwd == path or cwd.startswith(path + "/")


def _session(pane: _Pane, now: int) -> Session:
    state = pane.state or ("unknown" if pane.proc else "exited")
    return Session(
        pane=pane.pane,
        window=pane.window,
        tool=pane.tag_tool or (pane.proc.tool if pane.proc else None),
        state=state,
        state_age=now - int(pane.state_at) if re.fullmatch(r"[0-9]+", pane.state_at) else None,
        auto_approve=harness.auto_approve(pane.proc.args) if pane.proc else None,
        running=pane.proc is not None,
        opencode_session=pane.oc_session or None,
        tagged=bool(pane.tag_tool),
        title=pane.title or None,
    )


def _pick(panes: list[_Pane], path: str) -> _Pane | None:
    """A live harness beats a pane left over from an earlier one."""
    found = [p for p in panes if p.tag_wt == path]
    found += [p for p in panes if not p.tag_wt and _under(p.cwd, path)]
    found.sort(key=lambda p: 0 if p.proc and p.state != "exited" else 1)
    return found[0] if found else None


def load(project: Project, *, fast: bool = False) -> list[Entry]:
    """Every worktree in git's order. ``fast`` skips the status and merge checks."""
    cwd = project.here
    default = project.default_branch()
    default_ref = None
    if default and proc.ok(
        ["git", "show-ref", "--verify", "--quiet", f"refs/heads/{default}"],
        cwd=cwd,
        env=git.safe_env(),
    ):
        default_ref = f"refs/heads/{default}"
    trees = git.worktrees(cwd)
    if state.covering(project.root) is not None:
        for tree in trees:
            if tree.path.is_dir():
                git.check_links(tree.path, project.root)
    if fast:
        all_facts = [_Facts(fs.canonical(w.path), w.head, w.branch) for w in trees]
    else:
        all_facts = [_facts(w, default_ref, cwd) for w in trees]
    panes = _panes()
    tagged = _first_windows([(p.tag_wt, p.window_id) for p in panes])
    agents = [p for p in panes if p.tag_tool or p.proc]
    claims = ledger.read(project)
    holders: dict[str, dict[str, Any]] = claims.get("holders") or {}
    queue: list[dict[str, Any]] = claims.get("queue") or []
    now = int(time.time())
    entries: list[Entry] = []
    for f in all_facts:
        key = str(f.path)
        pane = _pick(agents, key)
        entries.append(
            Entry(
                branch=f.branch,
                name=f.path.name,
                path=f.path,
                detached=f.branch is None,
                dirty=f.dirty,
                has_conflicts=f.has_conflicts,
                ahead=f.ahead,
                behind=f.behind,
                rebase_conflicts=f.rebase_conflicts,
                integrated=f.integrated,
                state=f.state,
                fresh=f.fresh,
                operation=f.operation,
                default_branch=default,
                claims=[r for r, h in holders.items() if h.get("wt") == key],
                unacked_grants=[
                    r
                    for r, h in holders.items()
                    if h.get("wt") == key
                    and h.get("granted_at") is not None
                    and h.get("acked_at") is None
                ],
                queued=[r for e in queue if e.get("wt") == key for r in e.get("res", [])],
                launch=launch.read(f.path),
                window_id=tagged.get(key),
                session=_session(pane, now) if pane else None,
            )
        )
    return entries


def resolve(entries: list[Entry], name: str, what: str) -> Entry:
    """The one entry a path, branch or folder name names; a path wins outright."""
    found = [e for e in entries if str(e.path) == name]
    if not found:
        found = [e for e in entries if name in (e.branch, e.name)]
    if not found:
        raise DotError(f"{what}: no worktree for '{name}'")
    if len(found) > 1:
        paths = ", ".join(str(e.path) for e in found)
        raise DotError(
            f"{what}: '{name}' names more than one worktree ({paths}); pass the folder path"
        )
    return found[0]


def live(entries: list[Entry], *extra: str) -> list[str]:
    """Paths of the worktrees whose session runs a harness, plus ``extra``."""
    running = [
        str(e.path)
        for e in entries
        if e.session and e.session.running and e.session.state != "exited"
    ]
    return sorted({*running, *extra})


def labels(project: Project) -> dict[str, str]:
    """{worktree path: branch, or folder name when detached}: how claim holders print."""
    return {str(w.path): w.branch or w.path.name for w in git.worktrees(project.here)}


def conflict_files(entries: list[Entry], cwd: Path) -> dict[Path, list[str] | None]:
    """The files a merge of the default branch would conflict in, for the entries whose
    rebase would conflict; None when git could not tell."""
    default = next((e.default_branch for e in entries if e.default_branch), None)
    out: dict[Path, list[str] | None] = {}
    if default is None:
        return out
    for entry in entries:
        if not entry.rebase_conflicts:
            continue
        head = proc.capture(
            ["git", "-C", entry.path, "rev-parse", "HEAD"],
            env=git.safe_env(),
            check=False,
            stderr=True,
        )
        if head.returncode != 0:
            continue
        merged = proc.capture(
            [
                "git",
                "merge-tree",
                "--write-tree",
                "--name-only",
                "--no-messages",
                default,
                head.stdout.strip(),
            ],
            cwd=cwd,
            env=git.safe_env(),
            check=False,
            stderr=True,
        )
        if merged.returncode in (0, 1):
            out[entry.path] = sorted({f for f in merged.stdout.split("\n")[1:] if f})
        else:
            out[entry.path] = None
    return out


def _session_json(session: Session | None) -> dict[str, Any] | None:
    if session is None:
        return None
    return {
        "pane": session.pane,
        "window": session.window,
        "tool": session.tool,
        "state": session.state,
        "state_age": session.state_age,
        "auto_approve": session.auto_approve,
        "running": session.running,
        "opencode_session": session.opencode_session,
        "tagged": session.tagged,
        "title": session.title,
    }


def as_json(
    entries: list[Entry], files: dict[Path, list[str] | None] | None = None
) -> list[dict[str, Any]]:
    """The ``wt ls --json`` objects; ``files`` adds ``conflict_files``."""
    out: list[dict[str, Any]] = []
    for e in entries:
        item: dict[str, Any] = {
            "branch": e.branch,
            "name": e.name,
            "path": str(e.path),
            "detached": e.detached,
            "dirty": e.dirty,
            "has_conflicts": e.has_conflicts,
            "ahead": e.ahead,
            "behind": e.behind,
            "rebase_conflicts": e.rebase_conflicts,
            "integrated": e.integrated,
            "state": e.state,
            "fresh": e.fresh,
            "operation": e.operation,
            "default_branch": e.default_branch,
            "claims": e.claims,
            "unacked_grants": e.unacked_grants,
            "queued": e.queued,
            "launch": None
            if e.launch is None
            else {"harness": e.launch.harness, "model": e.launch.model, "effort": e.launch.effort},
            "window_id": e.window_id,
            "session": _session_json(e.session),
        }
        if files is not None:
            item["conflict_files"] = files.get(e.path)
        out.append(item)
    return out
