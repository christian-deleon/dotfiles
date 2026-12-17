"""The export every sandbox mounts read-only at the same path:

    $XDG_STATE_HOME/dotfiles/sb/export/
      current -> <id>        the export sandboxes use
      <id>/dotfiles/         git archive of the production checkout's HEAD
      <id>/dotfiles.bundle   its history up to HEAD, which the guest clones into ~/.dotfiles
      <id>/agent-files/      git archive of the private agent-files' HEAD, when it is here
      <id>/home/             the harness homes rendered from it (no MCP servers)
      <id>/complete          written last

Never the checkouts themselves, which hold generated configs with real tokens. An
``<id>`` stands for both commits, the active profile and the harnesses, so nothing is
rebuilt while they stay the same. Homes are rendered through
``current``, so every path in them, and every link the guest makes to them, stays valid
when a later export replaces this one.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import os
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

from dotcli.core import fs, lock, paths, ui
from dotcli.core.errors import DotError
from dotcli.engine.model import HARNESSES
from dotcli.sb import state

_KEEP = 3


def source() -> Path:
    """The checkout exported: production, or ``DOT_SB_EXPORT_FROM`` for trying a branch."""
    moved = os.environ.get("DOT_SB_EXPORT_FROM")
    return Path(moved) if moved else paths.PRODUCTION


def root() -> Path:
    return state.home() / "export"


def guest_launch(export: Path) -> Path:
    return export / "current/dotfiles/sbx/guest/launch"


def _profile_name() -> str:
    from dotcli.engine import profiles

    return profiles.active_name(source()) or ""


def render(home: Path, root: Path) -> None:
    """The harness homes for ``root``'s ai/, as ``dot self update`` would configure them,
    into ``home``. OpenCode's config dir is the stowed package on a host, so it starts
    as a copy of that here. Progress lines are dropped; warnings are passed on."""
    from dotcli.ai.install import render_home
    from dotcli.engine import profiles

    stowed = root / "opencode/.config/opencode"
    if stowed.is_dir():
        shutil.copytree(stowed, home / ".config/opencode", symlinks=True)
    name = _profile_name()
    profile = profiles.load(root, name) if name and profiles.path(root, name).is_file() else None
    said = io.StringIO()
    with contextlib.redirect_stderr(said):
        render_home(home, HARNESSES, root=root, profile=profile, mcp=False)
    for line in said.getvalue().splitlines():
        if line.startswith("dot: "):
            print(line, file=sys.stderr, flush=True)


def _head(checkout: Path) -> str | None:
    found = subprocess.run(
        ["git", "-C", str(checkout), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    return found.stdout.strip() if found.returncode == 0 else None


def _bundle(checkout: Path, dest: Path) -> None:
    """HEAD and its branch, so a clone checks out that branch at the exported commit."""
    branch = subprocess.run(
        ["git", "-C", str(checkout), "symbolic-ref", "-q", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()
    refs = [branch] if branch else []
    done = subprocess.run(
        ["git", "-C", str(checkout), "bundle", "create", "--quiet", str(dest), "HEAD", *refs],
        capture_output=True,
        text=True,
        check=False,
    )
    if done.returncode != 0:
        raise DotError(f"git bundle of {checkout} failed: {done.stderr.strip()}")


def _archive(checkout: Path, rev: str, dest: Path) -> None:
    # The archive of an empty tree is only end-of-archive blocks, which tarfile's
    # stream reader refuses.
    listed = subprocess.run(
        ["git", "-C", str(checkout), "ls-tree", "--name-only", rev],
        capture_output=True,
        text=True,
        check=False,
    )
    if listed.returncode == 0 and not listed.stdout.strip():
        dest.mkdir(parents=True, exist_ok=True)
        return
    with subprocess.Popen(
        ["git", "-C", str(checkout), "archive", "--format=tar", rev], stdout=subprocess.PIPE
    ) as archive:
        assert archive.stdout is not None
        with tarfile.open(fileobj=archive.stdout, mode="r|") as tar:
            tar.extractall(dest, filter="tar")
    if archive.returncode != 0:
        raise DotError(f"git archive of {checkout} failed")


def _collect(out: Path, current: str) -> None:
    done = sorted(
        (p for p in out.iterdir() if p.is_dir() and not p.is_symlink() and p.name != current),
        key=lambda p: (p / "complete").stat().st_mtime if (p / "complete").exists() else 0,
        reverse=True,
    )
    for old in done[_KEEP - 1 :]:
        shutil.rmtree(old, ignore_errors=True)


def refresh() -> Path:
    """Bring the export up to date; returns its root (the mount)."""
    checkout = source()
    rev = _head(checkout)
    if rev is None:
        raise DotError(f"cannot export {checkout}: not a git checkout with a commit")
    private = paths.agent_files_dir()
    private_rev = _head(private) if private.is_dir() else None
    key = f"{rev}\n{private_rev or ''}\n{_profile_name()}\n{','.join(HARNESSES)}\n"
    ident = hashlib.sha256(key.encode()).hexdigest()[:16]
    out = root()
    out.mkdir(exist_ok=True)
    link = out / "current"
    with lock.held(out.parent / "export.lock", timeout=120):
        dest = out / ident
        if (dest / "complete").is_file():
            if not link.is_symlink() or str(link.readlink()) != ident:
                fs.symlink(ident, link)
            return out
        shutil.rmtree(dest, ignore_errors=True)
        _archive(checkout, rev, dest / "dotfiles")
        _bundle(checkout, dest / "dotfiles.bundle")
        if private_rev:
            _archive(private, private_rev, dest / "agent-files")
        before = str(link.readlink()) if link.is_symlink() else None
        fs.symlink(ident, link)
        try:
            render(dest / "home", link / "dotfiles")
        except BaseException:
            if before:
                fs.symlink(before, link)
            raise
        (dest / "complete").write_text(rev + "\n")
        ui.info(f"Exported {checkout} at {rev[:12]} for sandboxes")
        _collect(out, ident)
    return out
