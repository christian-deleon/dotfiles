"""Links, backups and file writes that never leave a half-written file behind."""

from __future__ import annotations

import os
import shutil
import tempfile
from contextlib import suppress
from pathlib import Path

from dotcli.core import ui
from dotcli.core.changes import Changes


def tilde(path: Path, home: Path) -> str:
    """``~/rel`` for a path under ``home``, else the path itself."""
    try:
        return f"~/{path.relative_to(home)}"
    except ValueError:
        return str(path)


def canonical(path: Path) -> Path:
    """The physical path of a folder; the path as given when it is no folder."""
    return Path(os.path.realpath(path)) if path.is_dir() else path


def same_file(a: Path, b: Path) -> bool:
    """``test a -ef b``: both exist and are the same file once links are followed."""
    try:
        return a.samefile(b)
    except OSError:
        return False


def symlink(src: Path | str, dest: Path) -> None:
    """``ln -snf``: point ``dest`` at ``src``, replacing a file or link there in one step."""
    tmp = dest.parent / f".{dest.name}.{os.getpid()}.link"
    with suppress(FileNotFoundError):
        tmp.unlink()
    tmp.symlink_to(src)
    try:
        tmp.replace(dest)
    except OSError:
        tmp.unlink()
        raise


def ensure_link(src: Path, dest: Path, *, home: Path, changes: Changes) -> bool:
    """Link ``dest`` to ``src`` without a backup; True only when the link changed."""
    if dest.is_symlink() and same_file(dest, src):
        return False
    symlink(src, dest)
    changes.note(f"linked {tilde(dest, home)}")
    return True


def is_dotfiles_link(path: Path, root: Path) -> bool:
    """A symlink whose text, or resolved target, is inside the dotfiles checkout."""
    if not path.is_symlink():
        return False
    raw = str(path.readlink())
    real = root.resolve()
    if raw.startswith((f"{root}/", f"{real}/")):
        return True
    return os.path.realpath(path).startswith(f"{real}/")


def backup(path: Path, *, root: Path, home: Path, backup_dir: Path) -> None:
    """Copy ``path`` into ``backup_dir`` before it is replaced.

    Links into the repo hold nothing to keep. An earlier backup is never overwritten:
    the next free ``.N`` suffix is used, so the first backup stays the user's original.
    A broken link is recorded as a file holding its target.
    """
    if not (path.exists() or path.is_symlink()) or is_dotfiles_link(path, root):
        return
    relative = tilde(path, home).removeprefix("~/")
    dest = backup_dir / relative
    suffix = ".broken-link-target" if path.is_symlink() and not path.exists() else ""
    out, n = Path(f"{dest}{suffix}"), 0
    while out.exists() or out.is_symlink():
        n += 1
        out = Path(f"{dest}.{n}{suffix}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    if suffix:
        out.write_text(str(path.readlink()) + "\n")
        ui.info(f"Noted broken link {relative}")
    elif path.is_dir():
        shutil.copytree(path, out, symlinks=False)
        ui.info(f"Backed up {relative}")
    else:
        shutil.copyfile(path, out)
        ui.info(f"Backed up {relative}")


def link_file(
    src: Path, dest: Path, *, root: Path, home: Path, backup_dir: Path, changes: Changes
) -> None:
    """Link ``dest`` to ``src``, backing up whatever was there first."""
    if dest.is_symlink() and same_file(dest, src):
        return
    backup(dest, root=root, home=home, backup_dir=backup_dir)
    symlink(src, dest)
    ui.info(f"Linked {tilde(dest, home)}")
    changes.note(f"linked {tilde(dest, home)}")


def _umask() -> int:
    mask = os.umask(0)
    os.umask(mask)
    return mask


def atomic_write(path: Path, data: str | bytes, *, mode: int | None = None) -> None:
    """Replace ``path`` with ``data`` through a temp file in the same directory.

    ``mode`` defaults to what a plain write would create under the current umask.
    """
    raw = data.encode() if isinstance(data, str) else data
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    tmp = Path(name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(raw)
        tmp.chmod(0o666 & ~_umask() if mode is None else mode)
        tmp.replace(path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
