"""A project's own harness, kept in its private home as ``harness``.

``tav``, ``wtc`` and ``wta`` launch it when the worktree has no saved harness of its
own. The machine profile still decides which harnesses may be set.
"""

from __future__ import annotations

from dotcli.ai import harness
from dotcli.core import agentfiles, paths
from dotcli.core.errors import USAGE, DotError
from dotcli.engine import profiles
from dotcli.engine.model import HARNESSES
from dotcli.projects.project import Project

FILE = "harness"
_NAMES = "cca|gra|oca|aga|toa"


def read(project: Project) -> str | None:
    """The harness named in the private home, or None when there is none or it is unknown."""
    file = project.home / FILE
    if not file.is_file():
        return None
    name = file.read_text().strip()
    return name if name in HARNESSES else None


def _chosen(name: str) -> str:
    found = harness.normalize(name)
    if found is None:
        raise DotError(f"Unknown AI tool: {name} (choose: {_NAMES})", USAGE)
    profile = profiles.active(paths.dotfiles_dir())
    if not harness.allowed(found, profile):
        profile_name = profile.name if profile else ""
        raise DotError(f"{found} is not in profiles/{profile_name}.yaml")
    return found


def set_(project: Project, name: str) -> None:
    """Write ``name`` (a harness or its alias) into the private home and commit it."""
    chosen = _chosen(name)
    root = agentfiles.ensure()
    file = project.home / FILE
    text = f"{chosen}\n"
    if file.is_file() and file.read_text() == text:
        return
    project.home.mkdir(parents=True, exist_ok=True)
    file.write_text(text)
    agentfiles.commit(
        root, f"projects/{project.name}/{FILE}", f"chore({project.name}): set harness to {chosen}"
    )


def clear(project: Project) -> None:
    """Remove the project's harness so launches fall back to ``AI_TOOL``."""
    file = project.home / FILE
    if not file.exists():
        return
    root = agentfiles.ensure()
    file.unlink()
    agentfiles.commit(
        root, f"projects/{project.name}/{FILE}", f"chore({project.name}): clear harness"
    )
