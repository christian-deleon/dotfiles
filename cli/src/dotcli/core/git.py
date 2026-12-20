"""Git plumbing for the repository a command runs in: its shared git dir, worktrees and
default branch. Every function takes the folder to run in; None means the current one."""

from __future__ import annotations

import os
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import NoReturn

from dotcli.core import proc, ui
from dotcli.core.errors import DotError

type Where = Path | None

_SAFE_CONFIG = (
    ("core.fsmonitor", "false"),
    ("core.hooksPath", "/dev/null"),
    ("safe.bareRepository", "explicit"),
    ("log.showSignature", "false"),
)
"""What a repository's own config could make a read-only query run: an fsmonitor hook
(status, diff), hooks, a bare repository planted inside a worktree, and gpg through
signature display in log. Command-scope config outranks the repository's files.
Diff, filter and merge drivers are chosen by name, so no override reaches them: the diff
queries pass --no-ext-diff and --no-textconv, and in a sandboxed project check_links
keeps git on the project's own config, which the sandbox mounts read-only."""


def safe_env() -> dict[str, str]:
    """``GIT_CONFIG_*`` variables that add ``_SAFE_CONFIG`` after any already set, for
    every git dot runs to read state, and for the bridge's dot processes."""
    found = os.environ.get("GIT_CONFIG_COUNT", "")
    base = int(found) if found.isdigit() else 0
    env = {"GIT_CONFIG_COUNT": str(base + len(_SAFE_CONFIG))}
    for i, (key, value) in enumerate(_SAFE_CONFIG, base):
        env[f"GIT_CONFIG_KEY_{i}"] = key
        env[f"GIT_CONFIG_VALUE_{i}"] = value
    return env


def _git(*args: str | Path, cwd: Where = None) -> str | None:
    """stdout without its trailing newline, or None when git fails."""
    result = proc.capture(["git", *args], cwd=cwd, env=safe_env(), check=False, stderr=True)
    return result.stdout.rstrip("\n") if result.returncode == 0 else None


def _real(path: Path) -> Path:
    return Path(os.path.realpath(path))


def _link(file: Path, prefix: str = "") -> Path | None:
    """The path ``file`` holds (after ``prefix``), resolved against its folder."""
    try:
        if file.is_symlink() or not file.is_file():
            return None
        line = file.read_text().split("\n", 1)[0]
    except OSError:
        return None
    if not line.startswith(prefix) or len(line) == len(prefix):
        return None
    return _real(file.parent / line.removeprefix(prefix))


def check_links(folder: Path, root: Path) -> None:
    """Refuse to let git run in ``folder`` unless it reaches ``root``'s own git dir.

    A sandbox can write a worktree's ``.git`` file and the files under
    ``.git/worktrees/<n>``; pointed at a git dir of its making, git on the host would
    read that dir's config and run the commands it names. So the nearest ``.git`` above
    ``folder`` must be ``root/.git`` itself, or a file naming ``root/.git/worktrees/<n>``
    whose ``commondir`` is ``root/.git`` and whose ``gitdir`` names that file back; and
    git started in ``folder`` must find ``root/.git``.
    """
    top, common = _real(root), _real(root / ".git")
    here = _real(folder)
    where = here
    while not os.path.lexists(where / ".git"):
        if where == where.parent:
            raise DotError(f"{here}: no git links lead to {common}; not running git there")
        where = where.parent
    dotgit = where / ".git"

    def refuse(why: str) -> NoReturn:
        raise DotError(
            f"{where}: its git links {why}, not {common}; a sandboxed agent may have "
            "rewritten them, so dot runs no git there. Run no git in that folder; from "
            f"the project, git -C {top} worktree repair {where} restores them"
        )

    if where == top:
        if dotgit.is_symlink() or not dotgit.is_dir():
            refuse("are not the project's own .git folder")
    else:
        own = _link(dotgit, "gitdir: ")
        if own is None or own.parent != common / "worktrees":
            refuse(f"point at {own or 'something unreadable'}")
        if _link(own / "commondir") != common:
            refuse(f"share {_link(own / 'commondir') or 'an unreadable folder'}")
        if _link(own / "gitdir") != _real(dotgit):
            refuse(f"belong to {_link(own / 'gitdir') or 'an unreadable folder'}")
    found = _git("rev-parse", "--path-format=absolute", "--git-common-dir", cwd=here)
    if found is None or _real(Path(found)) != common:
        refuse(f"lead git to {found or 'no repository'}")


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


def git_dir(cwd: Where = None) -> Path | None:
    """This worktree's own git dir: the common dir in a main checkout or a bare root."""
    found = _git("rev-parse", "--absolute-git-dir", cwd=cwd)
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
    return proc.ok(
        ["git", "-C", worktree, "ls-files", "--error-unmatch", "--", name], env=safe_env()
    )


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
        if _git("show-ref", "--verify", "--quiet", f"refs/heads/{branch}", cwd=cwd) is not None:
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
    return _git("merge-base", "--is-ancestor", a, b, cwd=cwd) is not None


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
        env=safe_env(),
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
    env = {**os.environ, **safe_env()}
    with subprocess.Popen(
        ["git", *diff], cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
    ) as source:
        ids = subprocess.run(
            ["git", "patch-id", "--stable"],
            cwd=cwd,
            env=env,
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
    plain = ["--no-ext-diff", "--no-textconv"]
    squashed = _patch_ids(["diff", *plain, base, head], cwd)
    if squashed and squashed[0] in _patch_ids(
        ["log", *plain, "--no-merges", "-n", "200", "-p", f"{base}..{target}"], cwd
    ):
        return True
    cherry = _git("cherry", target, head, cwd=cwd)
    return bool(cherry) and not any(line.startswith("+") for line in cherry.split("\n"))
