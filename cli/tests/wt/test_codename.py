"""Codename folders for new worktrees: never a name a folder, branch or past
conversation uses."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from dotcli.ai import history
from dotcli.core.errors import DotError
from dotcli.wt import codename
from tests.conftest import system_path
from tests.git_fixtures import git, make_bare_project
from tests.wt.conftest import REAL_OPENCODE_DIRS


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("DOT_WT_CODENAME_ADJ", "calm")
    monkeypatch.setenv("DOT_WT_CODENAME_NOUN", "otter")
    return make_bare_project(tmp_path)


def test_the_lists_hold_distinct_words() -> None:
    assert len(set(codename.ADJECTIVES)) == len(codename.ADJECTIVES) == 48
    assert len(set(codename.NOUNS)) == len(codename.NOUNS) == 48


def test_reserving_creates_the_folder(root: Path) -> None:
    assert codename.reserve(root) == root / "calm-otter"
    assert (root / "calm-otter").is_dir()


@pytest.mark.parametrize(
    "taken_by", ["folder", "branch", "claude", "grok", "antigravity", "topsoil"]
)
def test_a_taken_name_gets_a_suffix(root: Path, taken_by: str) -> None:
    path = root / "calm-otter"
    match taken_by:
        case "folder":
            path.mkdir()
        case "branch":
            git("branch", "calm-otter", "main", cwd=root)
        case "claude":
            history.claude_project_dir(path).mkdir(parents=True)
        case "grok":
            history.grok_sessions_dir(path).mkdir(parents=True)
        case "topsoil":
            sessions = Path.home() / ".topsoil/sessions"
            sessions.mkdir(parents=True)
            encoded = history.topsoil_encode_cwd(str(path))
            (sessions / f"{encoded}.json").write_text(
                json.dumps(
                    {
                        "id": "t1",
                        "cwd": str(path),
                        "messages": [{"role": "user", "parts": [{"type": "text", "text": "hi"}]}],
                    }
                )
            )
        case _:
            cache = Path.home() / ".gemini/antigravity-cli/cache/last_conversations.json"
            cache.parent.mkdir(parents=True)
            cache.write_text(json.dumps({str(path): ""}))
    found = codename.reserve(root)
    assert re.fullmatch(r"calm-otter-[0-9a-f]{4}", found.name)


def test_opencode_is_asked_once_per_search(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "oc"
    folder.mkdir()
    sessions = {"data": [{"id": "1", "title": "t", "directory": str(root / "calm-otter")}]}
    (folder / "sessions.json").write_text(json.dumps(sessions))
    (folder / "opencode").write_text(
        f"#!/bin/sh\necho x >> {folder}/calls\ncat {folder}/sessions.json\n"
    )
    (folder / "opencode").chmod(0o755)
    monkeypatch.setenv("PATH", system_path(folder))
    monkeypatch.setattr(history, "opencode_dirs", REAL_OPENCODE_DIRS)
    found = codename.reserve(root)
    assert found.name.startswith("calm-otter-")
    assert (folder / "calls").read_text() == "x\n"


def test_no_free_name(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def taken(*args: object) -> bool:
        return False

    monkeypatch.setattr(codename, "_free", taken)
    with pytest.raises(DotError, match="no free folder name under"):
        codename.reserve(root)


def test_a_name_whose_folder_cannot_be_made_is_passed_over(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DOT_WT_CODENAME_NOUN", "otter heron")
    real = Path.mkdir

    def mkdir(self: Path, *args: object, **kwargs: object) -> None:
        if self.name == "calm-otter":
            raise PermissionError(13, "Permission denied", str(self))
        real(self, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(Path, "mkdir", mkdir)
    assert codename.reserve(root) == root / "calm-heron"
