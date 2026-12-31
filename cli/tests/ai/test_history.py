"""Where each harness keeps past conversations for a folder, and which one to resume."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from dotcli.ai import history
from tests.conftest import system_path


def summary(folder: Path, name: str, **fields: object) -> None:
    (folder / name).mkdir(parents=True)
    (folder / name / "summary.json").write_text(json.dumps({"info": {"id": name}, **fields}))


def test_claude_keys_the_folder_by_its_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    wt = tmp_path / "p.q" / "amber-bison"
    wt.mkdir(parents=True)
    key = "".join(c if c.isascii() and c.isalnum() else "-" for c in str(wt))
    assert history.claude_project_dir(wt) == Path.home() / ".claude/projects" / key
    assert not history.has_history("claude", wt)
    (Path.home() / ".claude/projects" / key).mkdir(parents=True)
    assert not history.has_history("claude", wt)
    (Path.home() / ".claude/projects" / key / "s.jsonl").write_text("{}\n")
    assert history.has_history("claude", wt)
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "cfg"))
    assert history.claude_project_dir(wt) == tmp_path / "cfg/projects" / key
    assert not history.has_history("claude", wt)


def test_antigravity_reads_its_conversation_cache(tmp_path: Path) -> None:
    cache = Path.home() / ".gemini/antigravity-cli/cache/last_conversations.json"
    assert history.antigravity_conversations() == {}
    cache.parent.mkdir(parents=True)
    cache.write_text(json.dumps({str(tmp_path / "a"): "c1", str(tmp_path / "b"): ""}))
    assert history.has_history("antigravity", tmp_path / "a")
    assert not history.has_history("antigravity", tmp_path / "b")
    assert not history.has_history("antigravity", tmp_path / "c")
    assert set(history.antigravity_conversations()) == {str(tmp_path / "a"), str(tmp_path / "b")}


def test_grok_resumes_the_latest_real_parent_session(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    wt = tmp_path / "w t"
    wt.mkdir()
    folder = history.grok_sessions_dir(wt)
    assert folder == Path.home() / ".grok/sessions" / str(wt).replace("/", "%2F").replace(
        " ", "%20"
    )
    assert history.grok_resume_id(wt) is None
    summary(folder, "old", generated_title="t", last_active_at="2026-01-01")
    summary(folder, "new", num_chat_messages=3, last_active_at="2026-03-01")
    summary(folder, "empty", num_chat_messages=1, last_active_at="2026-04-01")
    summary(folder, "sub", session_kind="subagent", generated_title="x", last_active_at="2026-05")
    summary(folder, "upd", generated_title="u", updated_at="2026-02-01")
    assert history.grok_resume_id(wt) == "new"
    assert history.has_history("grok", wt)
    monkeypatch.setenv("GROK_HOME", str(tmp_path / "g"))
    assert history.grok_resume_id(wt) is None


@pytest.fixture
def opencode(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An opencode that logs its arguments and prints the sessions in sessions.json."""
    folder = tmp_path / "oc"
    folder.mkdir()
    (folder / "opencode").write_text(
        f'#!/bin/sh\necho "$*" >> {folder}/calls\ncat {folder}/sessions.json\n'
    )
    (folder / "opencode").chmod(0o755)
    monkeypatch.setenv("PATH", system_path(folder))
    return folder


def test_opencode_resumes_the_newest_active_root_session(opencode: Path, tmp_path: Path) -> None:
    sessions = [
        {"id": "placeholder", "title": "New session - 2026", "directory": "/a"},
        {"id": "untitled-used", "title": "", "tokens": {"input": 5}, "directory": "/a"},
        {"id": "titled", "title": "fix it", "directory": "/a"},
    ]
    (opencode / "sessions.json").write_text(json.dumps({"data": sessions}))
    assert history.opencode_resume_id(tmp_path) == "untitled-used"
    calls = (opencode / "calls").read_text()
    assert calls == (
        f"api session.list --param directory={tmp_path} --param parentID=null "
        "--param archived=false --param order=desc --param limit=20\n"
    )


def test_opencode_dirs_lists_every_folder_with_a_real_session_in_one_call(
    opencode: Path,
) -> None:
    sessions = [
        {"id": "1", "title": "New session - x", "directory": "/p/idle"},
        {"id": "2", "title": "work", "directory": "/p/amber-bison"},
        {"id": "3", "tokens": {"output": 1}, "directory": "/p/calm-otter"},
    ]
    (opencode / "sessions.json").write_text(json.dumps({"data": sessions}))
    assert history.opencode_dirs() == {"/p/amber-bison", "/p/calm-otter"}
    assert len((opencode / "calls").read_text().splitlines()) == 1


def test_opencode_without_the_binary_or_with_bad_output(
    opencode: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (opencode / "sessions.json").write_text("not json")
    assert history.opencode_resume_id(tmp_path) is None
    assert history.opencode_dirs() == set()
    monkeypatch.setenv("PATH", system_path())

    def which(name: str) -> None:
        return None

    monkeypatch.setattr(history.proc, "which", which)
    assert history.opencode_resume_id(tmp_path) is None
    assert not history.has_history("opencode", tmp_path)


def _topsoil_session(path: Path, cwd: Path, *, sid: str, messages: int = 1) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    body = {
        "id": sid,
        "cwd": str(cwd),
        "updatedAt": 1,
        "messages": [{"role": "user", "parts": [{"type": "text", "text": "hi"}]}] * messages,
    }
    path.write_text(json.dumps(body))


def test_topsoil_encodes_the_cwd_the_way_the_cli_does() -> None:
    assert history.topsoil_encode_cwd("/tmp/p.q/amber-bison") == "tmp-p-q-amber-bison-45e6c891e40a"
    assert history.topsoil_encode_cwd("/") == "42099b4af021"


def test_topsoil_finds_legacy_and_scoped_sessions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    wt = tmp_path / "p.q" / "amber-bison"
    wt.mkdir(parents=True)
    encoded = history.topsoil_encode_cwd(str(wt))
    assert not history.has_history("topsoil", wt)

    legacy = Path.home() / ".topsoil/sessions" / f"{encoded}.json"
    _topsoil_session(legacy, wt, sid="legacy1")
    assert history.has_history("topsoil", wt)
    assert str(wt) in history.topsoil_dirs()

    legacy.unlink()
    scoped = Path.home() / ".topsoil/scopes/user-a/sessions" / f"{encoded}.json"
    _topsoil_session(scoped, wt, sid="scoped1")
    assert history.has_history("topsoil", wt)
    assert str(wt) in history.topsoil_dirs()

    scoped.write_text(json.dumps({"id": "empty", "cwd": str(wt), "messages": []}))
    assert not history.has_history("topsoil", wt)

    other = tmp_path / "topsoil-home"
    monkeypatch.setenv("TOPSOIL_HOME", str(other))
    assert history.topsoil_home() == other / ".topsoil"
    assert not history.has_history("topsoil", wt)
    monkeypatch.setenv("TOPSOIL_HOME", "relative")
    assert history.topsoil_home() == Path.home() / ".topsoil"
