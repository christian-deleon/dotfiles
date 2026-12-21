"""The private agent-files checkout: project and env overlays that stay out of public repos.

It is a submodule of the production dotfiles checkout, initialized on first use, unless
``DOT_AGENT_FILES`` names another location. Every commit made here is pushed, and one in
the production submodule is also recorded on the dotfiles' origin/main.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

from dotcli.core import paths, proc, ui
from dotcli.core.errors import DotError

SUBMODULE = "agent-files"
# The dotfiles branch that records the submodule pointer.
PARENT_BRANCH = "main"
# Fixed wording: the dotfiles repository is public and agent-files is private.
BUMP_MESSAGE = "chore(agent-files): bump overlay"
_NO_PROMPT = {"GIT_TERMINAL_PROMPT": "0"}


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


def commit(path: Path, subdir: str, message: str) -> None:
    """Commit what changed at ``subdir``, a folder or one file, and push it; silent when
    nothing did. A failed push only warns, the commit stays."""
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
    if proc.run(["git", "-C", path, "push", "--quiet"], env=_NO_PROMPT, check=False):
        ui.warn(f"committed in agent-files but could not push (cd {path} && git push)")
        return
    ui.info("Committed and pushed agent-files")
    if path == paths.PRODUCTION / SUBMODULE:
        _record_in_dotfiles(path)


def _git(repo: Path, *args: str, env: dict[str, str] | None = None) -> str | None:
    """stdout of a git command, or None when it fails."""
    done = proc.capture(["git", "-C", repo, *args], env=env, check=False)
    return done.stdout.strip() if done.returncode == 0 else None


def _record_in_dotfiles(checkout: Path) -> None:
    """Commit the submodule pointer on top of origin/main and push it there.

    The commit is built beside the production checkout's index and HEAD, so whatever
    that checkout has on disk or has not pushed never goes with it. The checkout only
    moves when the new commit is the one thing it lacks, which deploys no code.
    """
    parent = paths.PRODUCTION
    if _git(parent, "fetch", "-q", "origin", PARENT_BRANCH, env=_NO_PROMPT) is None:
        ui.warn(f"Could not fetch the dotfiles origin; {BUMP_MESSAGE!r} was not pushed")
        return
    base = _git(parent, "rev-parse", "FETCH_HEAD")
    head = _git(checkout, "rev-parse", "HEAD")
    recorded = _git(parent, "rev-parse", f"{base}:{SUBMODULE}")
    if not base or not head or not recorded or recorded == head:
        return
    if _git(checkout, "merge-base", "--is-ancestor", recorded, head) is None:
        ui.warn(
            "The dotfiles record an agent-files commit this checkout lacks; "
            "pointer left as is (run: dot project pull)"
        )
        return

    with tempfile.TemporaryDirectory(prefix="dot-bump.") as scratch:
        env = {"GIT_INDEX_FILE": f"{scratch}/index"}
        entry = f"160000,{head},{SUBMODULE}"
        # A tree written after a failed step would drop files from the branch.
        tree = (
            _git(parent, "read-tree", base, env=env) is not None
            and _git(parent, "update-index", "--cacheinfo", entry, env=env) is not None
            and _git(parent, "write-tree", env=env)
        )
    # commit-tree does not read commit.gpgsign by itself.
    signed = _git(parent, "config", "--type=bool", "--get", "commit.gpgsign") == "true"
    sign = ["-S"] if signed else []
    bump = tree and _git(parent, "commit-tree", *sign, tree, "-p", base, "-m", BUMP_MESSAGE)
    target = f"{bump}:refs/heads/{PARENT_BRANCH}"
    if not bump or proc.run(
        ["git", "-C", parent, "push", "--quiet", "--no-recurse-submodules", "origin", target],
        env=_NO_PROMPT,
        check=False,
    ):
        ui.warn(f"Could not push the agent-files pointer to the dotfiles origin/{PARENT_BRANCH}")
        return
    ui.info(f"Pushed {BUMP_MESSAGE!r} to the dotfiles origin/{PARENT_BRANCH}")

    current = _git(parent, "symbolic-ref", "--short", "-q", "HEAD")
    if current == PARENT_BRANCH and _git(parent, "rev-parse", "HEAD") == base:
        _git(parent, "merge", "--ff-only", "-q", bump)
