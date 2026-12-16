"""Git plumbing for the repository a command runs in: its shared git dir, worktrees and
default branch. Every function takes the folder to run in; None means the current one."""

from __future__ import annotations

import os
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from dotcli.core import proc, ui
from dotcli.core.errors import DotError

type Where = Path | None


def _git(*args: str | Path, cwd: Where = None) -> str | None:
    """stdout without its trailing newline, or None when git fails."""
    result = proc.capture(["git", *args], cwd=cwd, check=False, stderr=True)
    return result.stdout.rstrip("\n") if result.returncode == 0 else None


def require_merge_tree() -> None:
    """``merge-tree --write-tree``, which the merge checks use, needs git 2.38."""
    found = (_git("version") or "").removeprefix("git version ")
    parts = found.split(".")
    if len(parts) < 2 or not (parts[0].isdigit() and parts[1].split()[0].isdigit()):
        raise DotError(f"git 2.38 or newer is required (found {found or 'none'})")
    if (int(parts[0]), int(parts[1].split()[0])) < (2, 38):
        raise DotError(f"git 2.38 or newer is required (found {found})")


def common_dir(cwd: Where = None) -> Path:
    """The git dir every worktree shares, as git prints it (absolute, links kept)."""
    found = _git("rev-parse", "--path-format=absolute", "--git-common-dir", cwd=cwd)
    if not found:
        raise DotError("not inside a git repository")
    return Path(found)


def toplevel(cwd: Where = None) -> Path | None:
    """The worktree folder; None outside one, such as a bare project's root."""
    found = _git("rev-parse", "--show-toplevel", cwd=cwd)
    return Path(found) if found else None


def branch(cwd: Where = None) -> str | None:
    """The branch checked out; None when HEAD is detached."""
    return _git("symbolic-ref", "-q", "--short", "HEAD", cwd=cwd) or None


def is_bare(common: Path) -> bool:
    return _git(f"--git-dir={common}", "rev-parse", "--is-bare-repository") == "true"


def git_path(name: str, cwd: Where = None) -> Path | None:
    """``git rev-parse --git-path``, absolute: shared files resolve to the common dir."""
    found = _git("rev-parse", "--path-format=absolute", "--git-path", name, cwd=cwd)
    return Path(found) if found else None


def git_dir_of(worktree: Path) -> Path | None:
    """The worktree's own git dir, read from its .git so that usually no git runs."""
    dotgit = worktree / ".git"
    if dotgit.is_dir():
        return dotgit
    if dotgit.is_file():
        try:
            line = dotgit.read_text().split("\n", 1)[0]
        except OSError:
            line = ""
        if line.startswith("gitdir: ") and len(line) > len("gitdir: "):
            return worktree / line.removeprefix("gitdir: ")
    found = _git("-C", worktree, "rev-parse", "--path-format=absolute", "--git-dir")
    return Path(found) if found else None


def worktree_file(worktree: Path, name: str) -> Path | None:
    """File ``name`` in the worktree's own git dir, which git worktree remove deletes."""
    gitdir = git_dir_of(worktree)
    return gitdir / name if gitdir else None


def operation(gitdir: Path) -> str | None:
    """The operation stopped in ``gitdir``: rebase, merge, cherry-pick, revert or bisect."""
    if (gitdir / "rebase-merge").is_dir() or (gitdir / "rebase-apply").is_dir():
        return "rebase"
    for marker, name in (
        ("MERGE_HEAD", "merge"),
        ("CHERRY_PICK_HEAD", "cherry-pick"),
        ("REVERT_HEAD", "revert"),
        ("BISECT_LOG", "bisect"),
    ):
        if (gitdir / marker).is_file():
            return name
    return None


def is_tracked(worktree: Path, name: str) -> bool:
    return proc.ok(["git", "-C", worktree, "ls-files", "--error-unmatch", "--", name])


@dataclass(frozen=True)
class Worktree:
    path: Path
    head: str
    branch: str | None
    locked: bool = False


def worktrees(cwd: Where = None) -> list[Worktree]:
    """Every worktree in git's order, leaving out a bare repository's own entry."""
    listed = _git("worktree", "list", "--porcelain", "-z", cwd=cwd) or ""
    out: list[Worktree] = []
    fields: dict[str, str] = {}
    for line in [*listed.split("\0"), ""]:
        if line:
            key, _, value = line.partition(" ")
            fields[key] = value
            continue
        if "worktree" in fields and "bare" not in fields:
            branch = fields.get("branch")
            out.append(
                Worktree(
                    Path(fields["worktree"]),
                    fields.get("HEAD", ""),
                    branch.removeprefix("refs/heads/") if branch else None,
                    "locked" in fields,
                )
            )
        fields = {}
    return out


def default_branch(cwd: Where = None) -> str | None:
    """origin's HEAD, else a local main or master, else the shared git dir's HEAD."""
    ref = _git("symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD", cwd=cwd)
    if ref:
        return ref.removeprefix("origin/")
    for branch in ("main", "master"):
        if proc.ok(["git", "show-ref", "--verify", "--quiet", f"refs/heads/{branch}"], cwd=cwd):
            return branch
    return _git(f"--git-dir={common_dir(cwd)}", "symbolic-ref", "-q", "--short", "HEAD") or None


def fetch_origin(cwd: Where = None) -> None:
    """Fetch origin without prompting, in at most 20 seconds; warn and go on when it
    fails. ``DOT_NO_FETCH`` skips it."""
    if os.environ.get("DOT_NO_FETCH") or _git("remote", "get-url", "origin", cwd=cwd) is None:
        return
    env = {
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_SSH_COMMAND": os.environ.get("GIT_SSH_COMMAND") or "ssh -o BatchMode=yes",
    }
    try:
        fetched = (
            proc.run(
                ["git", "fetch", "--quiet", "origin"],
                cwd=cwd,
                env=env,
                check=False,
                input="",
                timeout=20,
            )
            == 0
        )
    except subprocess.TimeoutExpired:
        fetched = False
    if not fetched:
        ui.warn("could not fetch origin; using local refs")
    if not proc.ok(["git", "show-ref", "--verify", "--quiet", "refs/remotes/origin/HEAD"], cwd=cwd):
        proc.ok(["git", "remote", "set-head", "origin", "--auto"], cwd=cwd)


def _is_ancestor(a: str, b: str, cwd: Where) -> bool:
    return proc.ok(["git", "merge-base", "--is-ancestor", a, b], cwd=cwd)


def sync_default(branch: str, cwd: Where = None) -> str:
    """Bring the local default branch up to origin's when that only moves it forward,
    and return the ref new work starts from: never one behind origin.

    A diverged local branch is left alone, since resetting it would drop its unpushed
    commits; so is one checked out in a folder, which git refuses to move.
    """
    local, origin = f"refs/heads/{branch}", f"refs/remotes/origin/{branch}"
    o = _git("rev-parse", "-q", "--verify", f"{origin}^{{commit}}", cwd=cwd)
    loc = _git("rev-parse", "-q", "--verify", f"{local}^{{commit}}", cwd=cwd)
    if not o:
        if not loc:
            raise DotError(f"no branch {branch} here or on origin")
        return local
    if not loc or (loc != o and _is_ancestor(loc, o, cwd)):
        if _git("fetch", "--quiet", ".", f"{origin}:{local}", cwd=cwd) is not None:
            return local
        ui.warn(
            f"{branch} is checked out in a folder and behind origin; left as is, "
            f"starting from origin/{branch}"
        )
        return origin
    if loc != o and not _is_ancestor(o, loc, cwd):
        ahead = _git("rev-list", "--count", f"{origin}..{local}", cwd=cwd)
        ui.warn(
            f"{branch} has {ahead} commit(s) not on origin/{branch} and is behind it; "
            f"left as is, starting from origin/{branch}"
        )
        return origin
    return local


@dataclass(frozen=True)
class Merge:
    """How a commit stands against a branch."""

    reason: str | None
    """How it is already part of the branch: ancestor; trees, when merging it would change
    nothing; patch, when its squashed or cherry-picked diff matches commits there."""
    conflicts: bool
    """Not part of the branch, and merging it would conflict."""


def integration(head: str, target: str, cwd: Where = None, *, ahead: int | None = None) -> Merge:
    """Whether commit ``head`` is already part of ``target``. ``ahead``, when the caller
    has counted the commits of ``head`` missing from ``target``, saves the ancestor check."""
    if ahead is None:
        if _git("rev-parse", "-q", "--verify", f"{target}^{{commit}}", cwd=cwd) is None:
            return Merge(None, False)
        if _is_ancestor(head, target, cwd):
            return Merge("ancestor", False)
    elif ahead == 0:
        return Merge("ancestor", False)
    merged = proc.capture(
        ["git", "merge-tree", "--write-tree", "--no-messages", target, head],
        cwd=cwd,
        check=False,
        stderr=True,
    )
    if merged.returncode == 0 and merged.stdout.split("\n", 1)[0] == _git(
        "rev-parse", f"{target}^{{tree}}", cwd=cwd
    ):
        return Merge("trees", False)
    if _patch_in(head, target, cwd):
        return Merge("patch", False)
    return Merge(None, merged.returncode == 1)


def _patch_ids(diff: Sequence[str], cwd: Where) -> list[str]:
    """``git patch-id --stable`` of the output of git ``diff``: the first field of each line."""
    with subprocess.Popen(
        ["git", *diff], cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
    ) as source:
        ids = subprocess.run(
            ["git", "patch-id", "--stable"],
            cwd=cwd,
            stdin=source.stdout,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    return [line.split(b" ", 1)[0].decode() for line in ids.stdout.splitlines() if line]


def _patch_in(head: str, target: str, cwd: Where) -> bool:
    """True when the squashed diff of ``head`` since the merge base matches a commit on
    ``target``, or every commit of ``head`` is on ``target``, both by patch-id. Catches
    squash and cherry-pick merges even after later commits on ``target`` edit the lines."""
    base = _git("merge-base", target, head, cwd=cwd)
    if not base:
        return False
    squashed = _patch_ids(["diff", base, head], cwd)
    if squashed and squashed[0] in _patch_ids(
        ["log", "--no-merges", "-n", "200", "-p", f"{base}..{target}"], cwd
    ):
        return True
    cherry = _git("cherry", target, head, cwd=cwd)
    return bool(cherry) and not any(line.startswith("+") for line in cherry.split("\n"))
