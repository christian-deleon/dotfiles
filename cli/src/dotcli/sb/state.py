"""dot's record of its sandboxes, under ``$XDG_STATE_HOME/dotfiles/sb``: each sandbox's
bridge token and project root, the tmux panes whose agents run in one, and the
worktrees kept on the host with ``--no-sandbox``.

The bridge trusts only what is here: a token names the sandbox, and a pane counts as
the caller's only while it is registered to that sandbox and its process lives.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from dotcli.core import fs, git, paths

_PANE = re.compile(r"%([0-9]+)")


def _home() -> Path:
    return paths.state_dir() / "sb"


def home() -> Path:
    path = _home()
    path.mkdir(parents=True, exist_ok=True)
    path.chmod(0o700)
    return path


def sandbox_dir(name: str) -> Path:
    return home() / "sandboxes" / name


def remember(name: str, root: Path) -> None:
    """Record ``root`` as the sandbox's project: its folders' agents run in the sandbox."""
    folder = sandbox_dir(name)
    folder.mkdir(parents=True, exist_ok=True)
    fs.atomic_write(folder / "root", f"{root}\n")


def ensure(name: str, root: Path) -> str:
    """Record ``root`` as the sandbox's project; its token, made on first use."""
    remember(name, root)
    folder = sandbox_dir(name)
    found = token(name)
    if found:
        return found
    made = secrets.token_hex(24)
    fs.atomic_write(folder / "token", made + "\n", mode=0o600)
    return made


def _read(path: Path) -> str | None:
    try:
        return path.read_text().strip() or None
    except OSError:
        return None


def token(name: str) -> str | None:
    return _read(_home() / "sandboxes" / name / "token")


def root(name: str) -> Path | None:
    found = _read(_home() / "sandboxes" / name / "root")
    return Path(found) if found else None


def covering(folder: Path) -> Path | None:
    """The recorded project root that holds ``folder``, the innermost when roots nest."""
    real = Path(os.path.realpath(folder))
    found: list[Path] = []
    for name in names():
        top = root(name)
        if top is None:
            continue
        top = Path(os.path.realpath(top))
        if real == top or top in real.parents:
            found.append(top)
    return max(found, key=lambda p: len(p.parts), default=None)


def guard(folder: Path) -> None:
    """Refuse git in ``folder`` when it lies in a sandboxed project and its git links
    do not lead to that project's own git dir (see ``git.check_links``)."""
    top = covering(folder)
    if top is not None:
        git.check_links(folder, top)


def _host_file(folder: Path) -> Path:
    key = hashlib.sha256(os.fsencode(os.path.realpath(folder))).hexdigest()[:24]
    return _home() / "on-host" / key


def keep_on_host(folder: Path, on: bool) -> None:
    """Record ``--no-sandbox`` (``on``) or ``--sandbox`` for a worktree: its agents stay
    on the host until the other flag. Kept here, by the worktree's real path, since the
    sandbox can write anything in the worktree and its git dir."""
    file = _host_file(folder)
    if on:
        home()
        file.parent.mkdir(exist_ok=True)
        fs.atomic_write(file, f"{os.path.realpath(folder)}\n")
    else:
        file.unlink(missing_ok=True)


def on_host(folder: Path) -> bool:
    """Whether ``folder``, or a folder holding it, was kept on the host."""
    real = Path(os.path.realpath(folder))
    return any(_host_file(f).is_file() for f in (real, *real.parents))


def names() -> list[str]:
    folder = _home() / "sandboxes"
    return sorted(p.name for p in folder.iterdir() if p.is_dir()) if folder.is_dir() else []


def by_token(given: str) -> str | None:
    """The sandbox whose token this is."""
    if not given:
        return None
    for name in names():
        found = token(name)
        if found and hmac.compare_digest(found, given):
            return name
    return None


def forget(name: str) -> None:
    """Drop a removed sandbox's token and panes. Its root stays, so the project's windows
    keep running their agents in a sandbox (made again on first use), never the host."""
    folder = _home() / "sandboxes" / name
    for path in list(folder.iterdir()) if folder.is_dir() else []:
        if path.name == "root":
            continue
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path, ignore_errors=True)
        else:
            path.unlink(missing_ok=True)
    for file in _panes_dir().glob("*.json"):
        if _load(file).get("sandbox") == name:
            file.unlink(missing_ok=True)


@dataclass(frozen=True)
class Pane:
    sandbox: str
    tmux: str
    """The registering client's ``$TMUX``: which tmux server the pane is on."""
    pid: int
    """The process that runs the sandbox's agent in the pane."""


def _panes_dir() -> Path:
    return home() / "panes"


def _load(file: Path) -> dict[str, Any]:
    try:
        data: object = json.loads(file.read_text())
    except OSError, ValueError:
        return {}
    return cast(dict[str, Any], data) if isinstance(data, dict) else {}


def register_pane(pane: str, sandbox: str, *, tmux: str, pid: int) -> None:
    found = _PANE.fullmatch(pane)
    if found is None:
        return
    folder = _panes_dir()
    folder.mkdir(exist_ok=True)
    text = json.dumps({"sandbox": sandbox, "tmux": tmux, "pid": pid})
    fs.atomic_write(folder / f"{found[1]}.json", text + "\n")


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def pane(pane_id: str) -> Pane | None:
    """The registration of a pane whose agent still runs."""
    found = _PANE.fullmatch(pane_id)
    if found is None:
        return None
    data = _load(_panes_dir() / f"{found[1]}.json")
    sandbox, tmux, pid = data.get("sandbox"), data.get("tmux"), data.get("pid")
    if not isinstance(sandbox, str) or not isinstance(tmux, str) or not isinstance(pid, int):
        return None
    return Pane(sandbox, tmux, pid) if _alive(pid) else None
