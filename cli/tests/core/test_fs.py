from __future__ import annotations

import os
import stat
from pathlib import Path

import pytest

from dotcli.core import fs
from dotcli.core.changes import Changes


@pytest.fixture
def home(tmp_path: Path) -> Path:
    path = tmp_path / "home"
    path.mkdir()
    return path


def test_tilde(home: Path, tmp_path: Path) -> None:
    assert fs.tilde(home / ".claude" / "skills", home) == "~/.claude/skills"
    assert fs.tilde(tmp_path / "elsewhere", home) == str(tmp_path / "elsewhere")


def test_same_file_follows_links(tmp_path: Path) -> None:
    target = tmp_path / "t"
    target.write_text("x")
    link = tmp_path / "l"
    link.symlink_to(target)
    assert fs.same_file(link, target)
    assert not fs.same_file(link, tmp_path / "missing")
    assert not fs.same_file(tmp_path / "missing", tmp_path / "missing")


def test_symlink_replaces_a_file_or_link(tmp_path: Path) -> None:
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    dest = tmp_path / "dest"
    dest.write_text("old")
    fs.symlink(a, dest)
    assert str(dest.readlink()) == str(a)
    fs.symlink(b, dest)
    assert str(dest.readlink()) == str(b)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["a", "b", "dest"]


def test_ensure_link_changes_only_when_wrong(home: Path, tmp_path: Path) -> None:
    src = tmp_path / "src"
    src.write_text("x")
    changes = Changes()
    dest = home / ".tool"
    assert fs.ensure_link(src, dest, home=home, changes=changes)
    assert not fs.ensure_link(src, dest, home=home, changes=changes)
    assert changes.entries == ["linked ~/.tool"]


def test_link_file_backs_up_a_real_file_once(home: Path, tmp_path: Path) -> None:
    root = tmp_path / "dotfiles"
    root.mkdir()
    src = root / "pager.toml"
    src.write_text("new")
    dest = home / ".grok" / "pager.toml"
    dest.parent.mkdir()
    dest.write_text("mine")
    backups = home / "dotfiles_backup"
    changes = Changes()
    fs.link_file(src, dest, root=root, home=home, backup_dir=backups, changes=changes)
    fs.link_file(src, dest, root=root, home=home, backup_dir=backups, changes=changes)
    assert dest.is_symlink() and fs.same_file(dest, src)
    assert (backups / ".grok" / "pager.toml").read_text() == "mine"
    assert changes.entries == ["linked ~/.grok/pager.toml"]


def test_backup_keeps_the_first_copy_and_skips_repo_links(home: Path, tmp_path: Path) -> None:
    root = tmp_path / "dotfiles"
    root.mkdir()
    backups = home / "dotfiles_backup"
    file = home / ".localrc"
    file.write_text("one")
    fs.backup(file, root=root, home=home, backup_dir=backups)
    file.write_text("two")
    fs.backup(file, root=root, home=home, backup_dir=backups)
    assert (backups / ".localrc").read_text() == "one"
    assert (backups / ".localrc.1").read_text() == "two"

    repo_link = home / ".aliases"
    (root / ".aliases").write_text("a")
    repo_link.symlink_to(root / ".aliases")
    fs.backup(repo_link, root=root, home=home, backup_dir=backups)
    assert not (backups / ".aliases").exists()

    broken = home / ".broken"
    broken.symlink_to(tmp_path / "gone")
    fs.backup(broken, root=root, home=home, backup_dir=backups)
    assert (backups / ".broken.broken-link-target").read_text() == f"{tmp_path / 'gone'}\n"

    fs.backup(home / ".absent", root=root, home=home, backup_dir=backups)
    assert not (backups / ".absent").exists()


def test_atomic_write_modes(tmp_path: Path) -> None:
    file = tmp_path / "secret.json"
    fs.atomic_write(file, "{}\n", mode=0o600)
    assert file.read_text() == "{}\n"
    assert stat.S_IMODE(file.stat().st_mode) == 0o600

    plain = tmp_path / "plain"
    old = os.umask(0o022)
    try:
        fs.atomic_write(plain, b"x")
    finally:
        os.umask(old)
    assert stat.S_IMODE(plain.stat().st_mode) == 0o644
    assert [p.name for p in tmp_path.iterdir() if p.name.startswith(".")] == []


def test_changes_records_in_order() -> None:
    changes = Changes()
    changes.note("a")
    changes.note("b")
    assert changes.entries == ["a", "b"]


def test_canonical_resolves_folders_only(tmp_path: Path) -> None:
    (tmp_path / "real").mkdir()
    (tmp_path / "link").symlink_to(tmp_path / "real")
    assert fs.canonical(tmp_path / "link") == (tmp_path / "real").resolve()
    assert fs.canonical(tmp_path / "gone") == tmp_path / "gone"
