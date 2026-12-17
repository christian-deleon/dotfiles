"""A project's private AGENTS.md: kept in agent-files/projects/<name>/ and linked into
every worktree, for projects that cannot commit agent files or change .gitignore.

The links are hidden by a block in the shared .git/info/exclude, so one write covers
every worktree. A tracked or hand-made AGENTS.md is never replaced.
"""

from __future__ import annotations

import contextlib
import os
import shutil
from pathlib import Path

from dotcli.core import agentfiles, fs, git, paths, proc, ui
from dotcli.core.errors import DotError
from dotcli.projects.project import Project

BEGIN = "# >>> dot-agent-files >>>"
END = "# <<< dot-agent-files <<<"
_BLOCK = (BEGIN, "AGENTS.md", "CLAUDE.md", END)


def projects_dir() -> Path:
    return paths.agent_files_dir() / "projects"


def list_projects() -> list[str]:
    folder = projects_dir()
    if not folder.is_dir():
        return []
    return sorted(d.name for d in folder.iterdir() if d.is_dir() and not d.name.startswith("."))


def is_managed_link(path: Path) -> bool:
    """A link into agent-files, or the relative CLAUDE.md → AGENTS.md hop."""
    if not path.is_symlink():
        return False
    raw = str(path.readlink())
    directory = paths.agent_files_dir()
    return (
        raw == "AGENTS.md"
        or agentfiles.under(os.path.realpath(path), directory)
        or agentfiles.under(raw, directory)
    )


def _replaceable(worktree: Path) -> bool:
    path = worktree / "AGENTS.md"
    return not (path.exists() or path.is_symlink()) or is_managed_link(path)


def _refuse(worktree: Path) -> None:
    path = worktree / "AGENTS.md"
    if git.is_tracked(worktree, "AGENTS.md"):
        ui.info("Untrack it first if you want dot project to manage it")
        raise DotError(f"{path} is tracked in this repo — refusing to overwrite")
    ui.info("Move or delete it, then re-run")
    raise DotError(f"{path} exists and is not managed by dot project — refusing to overwrite")


def _loose(worktree: Path, name: str) -> bool:
    """An untracked regular file the project keeps by hand."""
    path = worktree / name
    return path.is_file() and not path.is_symlink() and not git.is_tracked(worktree, name)


def _adopt(project: Project, name: str, root: Path) -> None:
    """Give the entry an AGENTS.md: rename a lone CLAUDE.md there, else move in an
    untracked AGENTS.md (or CLAUDE.md) from the calling worktree. Each is committed."""
    home = root / "projects" / name
    src = home / "AGENTS.md"
    if not src.is_file() and (home / "CLAUDE.md").is_file():
        ui.info(f"Normalizing agent-files/{name}: CLAUDE.md → AGENTS.md")
        (home / "CLAUDE.md").rename(src)
        agentfiles.commit(root, f"projects/{name}", f"chore({name}): rename CLAUDE.md to AGENTS.md")
    if src.is_file() or project.top is None:
        return
    agents, claude = project.top / "AGENTS.md", project.top / "CLAUDE.md"
    has_claude = _loose(project.top, "CLAUDE.md")
    if _loose(project.top, "AGENTS.md"):
        moved, note = agents, str(agents)
        if has_claude:
            claude.unlink()
    elif has_claude:
        moved, note = claude, f"{claude} (renamed to AGENTS.md)"
    else:
        return
    home.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(moved, src)
    moved.unlink()
    ui.info(f"Migrated {note} → {src}")
    agentfiles.commit(root, f"projects/{name}", f"feat({name}): import agent file from project")


def _exclude(project: Project) -> Path:
    path = git.git_path("info/exclude", project.here)
    if path is None:
        raise DotError("Could not find .git/info/exclude")
    return path


def _without_block(text: str) -> list[str]:
    lines = text.split("\n")
    if lines[-1] == "":
        lines.pop()
    kept: list[str] = []
    skip = False
    for line in lines:
        if line == BEGIN:
            skip = True
        elif line == END:
            skip = False
        elif not skip:
            kept.append(line)
    return kept


def _write_exclude(project: Project) -> None:
    path = _exclude(project)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = path.read_text() if path.exists() else ""
    path.write_text("".join(f"{line}\n" for line in [*_without_block(text), *_BLOCK]))


def _clear_exclude(project: Project) -> None:
    path = _exclude(project)
    if not path.is_file():
        return
    text = path.read_text()
    if BEGIN in text:
        path.write_text("".join(f"{line}\n" for line in _without_block(text)))


def link(project: Project, name: str | None) -> None:
    """Link agent-files/projects/<name>/AGENTS.md into every worktree.

    ``name`` defaults to the project's. Without it the call is implicit (wt new runs
    it): no entry, or an AGENTS.md the project keeps itself, is skipped quietly, and the
    submodule clone never prompts.
    """
    explicit = name is not None
    name = name or project.name
    root = paths.agent_files_dir()
    if not (root / ".git").exists():
        if explicit:
            agentfiles.ensure()
        else:
            with contextlib.suppress(DotError):
                agentfiles.ensure(batch=True)

    _adopt(project, name, root)
    src = root / "projects" / name / "AGENTS.md"
    if not src.is_file():
        if not explicit:
            ui.info(f"agent-files: no entry for {name} — skipping")
            return
        if available := list_projects():
            ui.info(f"Available: {' '.join(available)}")
        else:
            ui.info(f"Create one at {src}")
        raise DotError(f"No project in agent-files: {name}")

    trees = project.worktrees()
    if not trees:
        raise DotError("No worktrees found")
    for worktree in trees:
        if _replaceable(worktree):
            continue
        if not explicit:
            ui.info(
                f"agent-files: {worktree / 'AGENTS.md'} already exists "
                "(tracked or unmanaged) — skipping"
            )
            return
        _refuse(worktree)

    for worktree in trees:
        fs.symlink(src, worktree / "AGENTS.md")
        if is_managed_link(worktree / "CLAUDE.md"):
            (worktree / "CLAUDE.md").unlink()
    _write_exclude(project)
    ui.info(f"Linked {name} in {len(trees)} worktree(s):")
    for worktree in trees:
        ui.info(f"  {worktree}")
    ui.info("Updated .git/info/exclude (shared across worktrees)")


def init(project: Project) -> None:
    """Give the project a private AGENTS.md and link it: an untracked one in this
    worktree moves in, else an empty one is created and committed in agent-files."""
    root = agentfiles.ensure()
    home = project.home
    src = home / "AGENTS.md"
    adoptable = project.top is not None and (
        _loose(project.top, "AGENTS.md") or _loose(project.top, "CLAUDE.md")
    )
    if not src.is_file() and not (home / "CLAUDE.md").is_file() and not adoptable:
        for worktree in project.worktrees():
            if not _replaceable(worktree):
                _refuse(worktree)
        home.mkdir(parents=True, exist_ok=True)
        src.write_text("")
        ui.info(f"Created {src}")
        agentfiles.commit(
            root, f"projects/{project.name}", f"feat({project.name}): scaffold project agent file"
        )
    link(project, project.name)


def unlink(project: Project) -> None:
    """Remove the managed links from every worktree and the exclude block."""
    removed = False
    for worktree in project.worktrees():
        for name in ("CLAUDE.md", "AGENTS.md"):
            path = worktree / name
            if is_managed_link(path):
                path.unlink()
                ui.info(f"Removed {path}")
                removed = True
    if removed:
        _clear_exclude(project)
        ui.info("Cleaned .git/info/exclude")
    else:
        ui.info("Nothing to unlink")


def status(project: Project) -> list[str]:
    trees = project.worktrees()
    lines = [f"Agent files for {project.root} ({len(trees)} worktree(s)):"]
    for worktree in trees:
        lines += ["", f"  {worktree}"]
        for name in ("AGENTS.md", "CLAUDE.md"):
            path, label = worktree / name, name.ljust(10)
            if is_managed_link(path):
                lines.append(f"    ✓ {label} → {path.readlink()}")
            elif path.is_symlink():
                lines.append(f"    ! {label} → {path.readlink()} (unmanaged symlink)")
            elif path.exists():
                lines.append(f"    ! {label} (regular file, not managed)")
            else:
                lines.append(f"    - {label} (absent)")
    exclude = _exclude(project)
    has_block = exclude.is_file() and BEGIN in exclude.read_text()
    lines += [
        "",
        "  ✓ .git/info/exclude has dot-agent-files block"
        if has_block
        else "  - .git/info/exclude has no dot-agent-files block",
    ]
    return lines


def pull() -> None:
    """Fast-forward agent-files to its origin branch, staying on the branch."""
    checkout = agentfiles.ensure()
    ui.info("Updating agent-files submodule...")
    branch = agentfiles.branch() or (
        proc.capture(
            ["git", "-C", checkout, "symbolic-ref", "--short", "-q", "HEAD"],
            check=False,
            stderr=True,
        ).stdout.strip()
    )
    if not branch:
        raise DotError(f"No branch configured for submodule {agentfiles.SUBMODULE} in .gitmodules")
    recorded = None
    if checkout == paths.PRODUCTION / agentfiles.SUBMODULE:
        recorded = (
            proc.capture(
                [
                    "git",
                    "-C",
                    paths.PRODUCTION,
                    "rev-parse",
                    "-q",
                    "--verify",
                    f"HEAD:{agentfiles.SUBMODULE}",
                ],
                check=False,
                stderr=True,
            ).stdout.strip()
            or None
        )

    from dotcli.engine import gitops

    fetched = proc.run(["git", "-C", checkout, "fetch", "origin", branch], check=False) == 0
    if not fetched or not gitops.fast_forward(checkout, branch, agentfiles.SUBMODULE, recorded):
        raise DotError("Could not update agent-files submodule")
    ui.info("agent-files updated")
