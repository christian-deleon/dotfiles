"""Directories of links into ``ai/``, kept in step with the source tree."""

from __future__ import annotations

import os
from collections.abc import Iterable, Sequence
from pathlib import Path

from dotcli.ai.target import Target
from dotcli.core import fs, ui


def visible(directory: Path) -> list[Path]:
    """A directory's entries as the shell's ``dir/*`` sees them: sorted, no dotfiles."""
    if not directory.is_dir():
        return []
    return sorted(p for p in directory.iterdir() if not p.name.startswith("."))


def clean_ai_symlinks(target: Target, directory: Path, keep: Iterable[str] = ()) -> None:
    """Remove links in ``directory`` that point into ``ai/`` (or the retired ``ecc/``),
    except the names in ``keep``. Real files are never touched."""
    kept = set(keep)
    prefixes = tuple(f"{target.root / sub}/" for sub in ("ai", "ecc"))
    for item in visible(directory):
        if not item.is_symlink() or item.name in kept:
            continue
        if str(item.readlink()).startswith(prefixes) or os.path.realpath(item).startswith(prefixes):
            item.unlink()
            target.changes.note(f"removed stale link {target.tilde(item)}")


def sync_links(target: Target, dest: Path, sources: Sequence[Path], collision: str) -> None:
    """Make ``dest`` hold a link ``<basename> -> source`` for each source, then drop every
    other link into ``ai/``.

    Links that are already right are kept, so running sessions never see an entry vanish.
    A real file in the way is left alone with a ``collision`` warning. When two sources
    share a basename the last wins.
    """
    dest.mkdir(parents=True, exist_ok=True)
    keep: set[str] = set()
    made = 0
    for src in reversed(sources):
        if src.name in keep:
            continue
        link = dest / src.name
        if link.is_symlink():
            if fs.same_file(link, src):
                keep.add(src.name)
                continue
        elif link.exists():
            ui.warn(f"{collision}: {link}")
            continue
        fs.symlink(src, link)
        keep.add(src.name)
        made += 1
    clean_ai_symlinks(target, dest, keep)
    if made:
        target.changes.note(f"linked {made} in {target.tilde(dest)}")


def link_entries(target: Target, src_dir: Path, dest_dir: Path) -> None:
    """Link each child of ``src_dir`` into ``dest_dir``; Claude's ``synced`` is skipped."""
    if not src_dir.is_dir():
        return
    sources = [p for p in visible(src_dir) if p.exists() and p.name != "synced"]
    sync_links(target, dest_dir, sources, "Path already exists, skipping")


def markdown_files(src: Path) -> list[Path]:
    """Every ``*.md`` file under ``src``, in path order."""
    return sorted(p for p in src.rglob("*.md") if p.is_file() and not p.is_symlink())


def link_rules_flat(target: Target, src: Path, dest: Path) -> None:
    """Link ``src/**/*.md`` into ``dest/<basename>``: Grok and Claude scan one level."""
    if not src.is_dir():
        return
    sync_links(target, dest, markdown_files(src), "Rule name collision, skipping")
