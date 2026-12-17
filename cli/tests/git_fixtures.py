"""Projects on disk: an origin, a plain clone of it, and the bare layout wt uses."""

from __future__ import annotations

import subprocess
from pathlib import Path


def git(*args: str | Path, cwd: Path | None = None) -> str:
    return subprocess.run(
        ["git", *map(str, args)], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


def write_gitconfig(home: Path) -> None:
    (home / ".gitconfig").write_text(
        "[user]\n\tname = T\n\temail = t@example.com\n"
        "[init]\n\tdefaultBranch = main\n"
        "[commit]\n\tgpgsign = false\n"
        '[protocol "file"]\n\tallow = always\n'
    )


def make_origin(parent: Path, name: str = "origin") -> Path:
    """A bare repository with one commit on main."""
    bare = parent / f"{name}.git"
    git("init", "--bare", "-q", bare)
    seed = parent / f"{name}-seed"
    git("clone", "-q", bare, seed)
    (seed / "README").write_text("1\n")
    git("add", "README", cwd=seed)
    git("commit", "-qm", "one", cwd=seed)
    git("push", "-q", "origin", "main", cwd=seed)
    return bare


def make_clone(parent: Path, name: str = "proj") -> Path:
    """A plain clone of a fresh origin: origin/HEAD points at main."""
    origin = make_origin(parent, f"{name}-origin")
    clone = parent / name
    git("clone", "-q", origin, clone)
    return clone


def make_bare_project(parent: Path, name: str = "proj") -> Path:
    """``<name>/.git`` a bare clone, with worktrees ``main`` and ``amber`` (branch feat)."""
    origin = make_origin(parent, f"{name}-origin")
    root = parent / name
    git("clone", "--bare", "-q", origin, root / ".git")
    git("worktree", "add", "-q", root / "main", "main", cwd=root)
    git("worktree", "add", "-q", "-b", "feat", root / "amber", "main", cwd=root)
    return root
