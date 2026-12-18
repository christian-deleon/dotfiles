"""The private agent-files checkout: project and env overlays that stay out of public repos.

It is a submodule of the production dotfiles checkout, initialized on first use, unless
``DOT_AGENT_FILES`` names another location. Changes are committed there but never
pushed, except where a caller asks (dot sb offer syncs its answers).
"""

from __future__ import annotations

import os
from pathlib import Path

from dotcli.core import paths, proc, ui
from dotcli.core.errors import DotError

SUBMODULE = "agent-files"


def under(path: str, directory: Path) -> bool:
    """``path`` is inside ``directory``, spelled as given or resolved."""
    return path.startswith((f"{directory}/", f"{directory.resolve()}/"))


def ensure(*, batch: bool = False) -> Path:
    """The checkout, initializing the submodule when it is missing.

    With ``batch`` (implicit calls), git and ssh fail instead of prompting, so a locked
    key or missing credential never hangs the caller.
    """
    path = paths.agent_files_dir()
    if (path / ".git").exists():
        return path
    if os.environ.get("DOT_AGENT_FILES"):
        if path.is_dir():
            return path
        raise DotError(f"agent-files not found at {path} (DOT_AGENT_FILES)")

    parent = paths.PRODUCTION
    ui.info("Initializing agent-files submodule...")
    env: dict[str, str] = {}
    if batch:
        ssh = (
            os.environ.get("GIT_SSH_COMMAND")
            or proc.capture(
                ["git", "-C", parent, "config", "--get", "core.sshCommand"], check=False
            ).stdout.strip()
            or "ssh"
        )
        env = {
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_SSH_COMMAND": f"{ssh} -o BatchMode=yes -o ConnectTimeout=10",
        }
    if proc.run(
        ["git", "-C", parent, "submodule", "update", "--init", SUBMODULE], env=env, check=False
    ):
        ui.info("Requires SSH access to git@github.com:christian-deleon/agent-files.git")
        raise DotError("Could not initialize agent-files submodule")
    _checkout_branch(path)
    return path


def branch() -> str:
    """The branch the production checkout's .gitmodules has the submodule track."""
    return proc.capture(
        [
            "git",
            "-C",
            paths.PRODUCTION,
            "config",
            "--file",
            ".gitmodules",
            "--get",
            f"submodule.{SUBMODULE}.branch",
        ],
        check=False,
        stderr=True,
    ).stdout.strip()


def _checkout_branch(path: Path) -> None:
    """``submodule update --init`` leaves a detached HEAD; put it on its configured
    branch so later commits land on it."""
    tracked = branch()
    if not tracked:
        return
    current = proc.capture(
        ["git", "-C", path, "symbolic-ref", "--short", "HEAD"], check=False, stderr=True
    ).stdout.strip()
    if current != tracked and proc.run(["git", "-C", path, "checkout", tracked], check=False):
        ui.warn("Could not check out branch in agent-files")


def commit(path: Path, subdir: str, message: str, *, push: bool = False) -> None:
    """Commit what changed at ``subdir``, a folder or one file; silent when nothing did.
    With ``push``, push the branch to its upstream too; a failed push only warns, the
    commit stays."""
    if not (path / ".git").exists():
        return
    status = proc.capture(
        ["git", "-C", path, "status", "--porcelain", "--", subdir], check=False, stderr=True
    )
    if not status.stdout.strip():
        return
    proc.ok(["git", "-C", path, "add", "--", subdir])
    if not proc.ok(["git", "-C", path, "commit", "-m", message]):
        return
    if not push:
        ui.info(f"Committed in agent-files (run: cd {path} && git push to sync)")
    elif proc.run(["git", "-C", path, "push", "--quiet"], check=False):
        ui.warn(f"committed in agent-files but could not push (cd {path} && git push)")
    else:
        ui.info("Committed and pushed agent-files")
