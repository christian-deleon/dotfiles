"""Run one command in every worktree folder."""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Sequence

from dotcli.core import git, ui
from dotcli.core.errors import DotError, Exit
from dotcli.projects.project import Project

_NOT_FOUND = 127


def each(project: Project, command: Sequence[str]) -> None:
    """One after another, going on after a failure; exit 1 if any failed."""
    trees = git.worktrees(project.here)
    if not trees:
        raise DotError("each: this project has no worktrees")
    ok = skipped = 0
    failures: list[str] = []
    for tree in trees:
        label = tree.branch or tree.path.name
        ui.out(f"\n── {label} ({tree.path})")
        if not tree.path.is_dir():
            ui.out("skipped: folder is gone (git worktree prune drops it)")
            skipped += 1
            continue
        try:
            code = subprocess.run(list(command), cwd=tree.path, check=False).returncode
        except FileNotFoundError:
            ui.warn(f"each: {command[0]}: command not found")
            code = _NOT_FOUND
        except PermissionError:
            ui.warn(f"each: {command[0]}: permission denied")
            code = 126
        sys.stdout.flush()
        if code < 0:
            code = 128 - code
        if code == 0:
            ok += 1
        else:
            failures.append(f"{label} ({code})")
    ui.out(f"\n{len(trees)} worktree(s): {ok} ok, {len(failures)} failed, {skipped} skipped")
    if failures:
        ui.out(f"failed: {', '.join(failures)}")
        raise Exit(1)
