"""dot's export: the production checkout's HEAD and the harness homes rendered from it,
behind a ``current`` link the sandboxes see through a read-only mount."""

from __future__ import annotations

from pathlib import Path

import pytest

from dotcli.core import paths
from dotcli.sb import export
from tests.git_fixtures import git


@pytest.fixture
def source(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    repo = tmp_path / "dotfiles"
    git("init", "-q", repo)
    (repo / "sbx/guest").mkdir(parents=True)
    (repo / "sbx/guest/launch").write_text("#!/bin/sh\n")
    (repo / "profiles").mkdir()
    (repo / "profiles/desk.yaml").write_text("items: [claude]\n")
    git("add", ".", cwd=repo)
    git("commit", "-qm", "one", cwd=repo)
    monkeypatch.setattr(paths, "PRODUCTION", repo)
    return repo


Rendered = list[tuple[Path, Path, str]]


@pytest.fixture
def rendered(monkeypatch: pytest.MonkeyPatch) -> Rendered:
    """Each render: the home, the dotfiles root it was given, and where ``current``
    pointed then."""
    calls: Rendered = []

    def render(home: Path, root: Path) -> None:
        calls.append((home, root, str(Path(export.root() / "current").readlink())))
        (home / ".claude").mkdir(parents=True)
        (home / ".claude/settings.json").write_text("{}\n")

    monkeypatch.setattr(export, "render", render)
    return calls


def test_refresh_exports_head_and_renders_through_current(source: Path, rendered: Rendered) -> None:
    (source / "uncommitted").write_text("not exported\n")
    out = export.refresh()
    assert out == export.root()
    current = out / "current"
    assert (current / "dotfiles/sbx/guest/launch").read_text() == "#!/bin/sh\n"
    assert not (current / "dotfiles/uncommitted").exists()
    assert (current / "home/.claude/settings.json").is_file()
    home, root, pointed = rendered[0]
    assert root == out / "current/dotfiles"
    assert home == out / pointed / "home"
    assert str(Path(current).readlink()) == pointed
    assert export.guest_launch(out) == out / "current/dotfiles/sbx/guest/launch"


def test_refresh_does_nothing_while_the_inputs_are_the_same(
    source: Path, rendered: Rendered
) -> None:
    export.refresh()
    export.refresh()
    assert len(rendered) == 1


def test_a_new_commit_or_profile_makes_a_new_export(
    source: Path, rendered: Rendered, monkeypatch: pytest.MonkeyPatch
) -> None:
    export.refresh()
    first = str(Path(export.root() / "current").readlink())
    (source / "README").write_text("2\n")
    git("add", ".", cwd=source)
    git("commit", "-qm", "two", cwd=source)
    export.refresh()
    second = str(Path(export.root() / "current").readlink())
    assert second != first
    assert (export.root() / "current/dotfiles/README").read_text() == "2\n"
    monkeypatch.setenv("DOTFILES_PROFILE", "desk")
    export.refresh()
    assert str(Path(export.root() / "current").readlink()) not in (first, second)
    assert len(rendered) == 3


def test_old_exports_are_dropped_but_the_last_three_stay(source: Path, rendered: Rendered) -> None:
    for n in range(5):
        (source / "README").write_text(f"{n}\n")
        git("add", ".", cwd=source)
        git("commit", "-qm", str(n), cwd=source)
        export.refresh()
    kept = sorted(p.name for p in export.root().iterdir() if p.name != "current")
    assert len(kept) == 3
    assert str(Path(export.root() / "current").readlink()) in kept


def test_an_unfinished_export_is_redone(source: Path, rendered: Rendered) -> None:
    export.refresh()
    current = export.root() / "current"
    (current / "complete").unlink()
    export.refresh()
    assert len(rendered) == 2
    assert (current / "complete").is_file()


def test_a_failed_render_puts_current_back(
    source: Path, rendered: Rendered, monkeypatch: pytest.MonkeyPatch
) -> None:
    export.refresh()
    before = str(Path(export.root() / "current").readlink())
    (source / "README").write_text("broken\n")
    git("add", ".", cwd=source)
    git("commit", "-qm", "broken", cwd=source)

    def broken(home: Path, root: Path) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(export, "render", broken)
    with pytest.raises(OSError):
        export.refresh()
    assert str(Path(export.root() / "current").readlink()) == before


def test_the_source_can_be_moved_for_tests(
    source: Path, rendered: Rendered, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    other = tmp_path / "other"
    git("clone", "-q", source, other)
    (other / "OTHER").write_text("x\n")
    git("add", ".", cwd=other)
    git("commit", "-qm", "other", cwd=other)
    monkeypatch.setenv("DOT_SB_EXPORT_FROM", str(other))
    export.refresh()
    assert (export.root() / "current/dotfiles/OTHER").is_file()


def test_the_real_render_writes_harness_homes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    empty = tmp_path / "nobin"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))
    root = paths.dotfiles_dir()
    home = tmp_path / "home"
    export.render(home, root)
    assert (home / ".claude/skills").is_dir()
    settings = (home / ".claude/settings.json").read_text()
    assert f"{root}/ai/hooks/session_state.sh" in settings
    assert (home / ".config/opencode/opencode.json").is_file()
    assert (home / ".grok/config.toml").is_file()
    assert (home / ".gemini/config/hooks.json").is_file()
