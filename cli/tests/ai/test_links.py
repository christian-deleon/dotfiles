from __future__ import annotations

from pathlib import Path

import pytest

from dotcli.ai import links
from tests.ai.conftest import MakeTarget, write


def test_link_entries_links_each_child_once(
    root: Path, home: Path, make_target: MakeTarget
) -> None:
    target = make_target()
    dest = home / ".claude" / "skills"
    write(root / "ai" / "skills" / "synced" / "SKILL.md", "")
    links.link_entries(target, root / "ai" / "skills", dest)
    assert sorted(p.name for p in dest.iterdir()) == ["alpha", "beta"]
    assert str((dest / "alpha").readlink()) == str(root / "ai" / "skills" / "alpha")
    assert target.changes.entries == ["linked 2 in ~/.claude/skills"]

    links.link_entries(target, root / "ai" / "skills", dest)
    assert target.changes.entries == ["linked 2 in ~/.claude/skills"]


def test_link_entries_prunes_only_links_into_ai(
    root: Path,
    home: Path,
    tmp_path: Path,
    make_target: MakeTarget,
    capsys: pytest.CaptureFixture[str],
) -> None:
    target = make_target()
    dest = home / ".grok" / "skills"
    dest.mkdir(parents=True)
    (dest / "gone").symlink_to(root / "ai" / "skills" / "gone")
    (dest / "legacy").symlink_to(root / "ecc" / "skills" / "legacy")
    (dest / "omarchy").symlink_to(tmp_path / "elsewhere")
    (dest / "alpha").mkdir()
    (dest / "beta").symlink_to(tmp_path / "wrong")

    links.link_entries(target, root / "ai" / "skills", dest)
    assert sorted(p.name for p in dest.iterdir()) == ["alpha", "beta", "omarchy"]
    assert (dest / "alpha").is_dir() and not (dest / "alpha").is_symlink()
    assert str((dest / "beta").readlink()) == str(root / "ai" / "skills" / "beta")
    assert f"Path already exists, skipping: {dest / 'alpha'}" in capsys.readouterr().err
    assert target.changes.entries == [
        "removed stale link ~/.grok/skills/gone",
        "removed stale link ~/.grok/skills/legacy",
        "linked 1 in ~/.grok/skills",
    ]


def test_missing_source_does_nothing(root: Path, home: Path, make_target: MakeTarget) -> None:
    target = make_target()
    links.link_entries(target, root / "ai" / "nope", home / ".claude" / "skills")
    assert not (home / ".claude").exists()


def test_rules_are_flattened_and_the_last_basename_wins(
    root: Path, home: Path, make_target: MakeTarget
) -> None:
    write(root / "ai" / "rules" / "work" / "one.md", "# Work one\n")
    target = make_target()
    dest = home / ".claude" / "rules"
    links.link_rules_flat(target, root / "ai" / "rules", dest)
    assert sorted(p.name for p in dest.iterdir()) == ["one.md", "two.md"]
    assert str((dest / "one.md").readlink()) == str(root / "ai" / "rules" / "work" / "one.md")
    assert target.changes.entries == ["linked 2 in ~/.claude/rules"]
