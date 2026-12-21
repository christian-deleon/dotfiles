from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any
from urllib.parse import quote

import pytest

from dotcli.ai.history import claude_folder_name
from dotcli.recall import talks
from dotcli.recall.config import Source
from dotcli.recall.entries import Export
from tests.recall.conftest import Configure

LONG = "Please work out why the pump leaks when the valve is shut. " * 3


@pytest.fixture
def source(configure: Configure) -> Source:
    return configure()


@pytest.fixture
def out(source: Source, tmp_path: Path) -> Export:
    return Export(tmp_path / "new", source.repos)


def write_lines(path: Path, items: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(i) + "\n" for i in items))


def said(role: str, text: str, day: str, cwd: Path, **fields: Any) -> dict[str, Any]:
    return {
        "type": role,
        "message": {"content": [{"type": "text", "text": text}]},
        "timestamp": f"{day}T12:00:00Z",
        "cwd": str(cwd),
        "gitBranch": "fix/42-leak",
        **fields,
    }


def claude(cwd: Path, sid: str, items: list[dict[str, Any]]) -> Path:
    path = Path.home() / ".claude/projects" / claude_folder_name(str(cwd)) / f"{sid}.jsonl"
    write_lines(path, items)
    return path


def entries(out: Export) -> dict[str, str]:
    return {
        str(p.relative_to(out.root / "talks")): p.read_text()
        for p in sorted((out.root / "talks").rglob("*.md"))
    }


def test_claude_becomes_one_entry_per_prompt_with_its_answers(source: Source, out: Export) -> None:
    cwd = source.checkout / "amber-fox"
    noise = "<system-reminder>ignore me</system-reminder>"
    claude(
        cwd,
        "s1",
        [
            said("user", f"{noise}{LONG}", "2026-03-01", cwd),
            said("assistant", "The seal is worn.", "2026-03-01", cwd),
            said("assistant", "Side work", "2026-03-01", cwd, isSidechain=True),
            said("user", "ok", "2026-03-02", cwd),
            said(
                "user",
                "Now fix it for real and tell me how, please, right away.",
                "2026-03-04",
                cwd,
            ),
            said("assistant", "Done.", "2026-03-04", cwd),
        ],
    )
    talks.export(source, out)
    found = entries(out)
    assert list(found) == ["claude-s1/000.md", "claude-s1/002.md"]
    first = found["claude-s1/000.md"]
    assert "**You:** Please work out" in first
    assert "**Agent:** The seal is worn." in first
    assert "ignore me" not in first
    assert "Side work" not in first
    assert 'date: "2026-03-01"' in first
    assert 'ticket: "widget#42"' in first
    assert 'date: "2026-03-04"' in found["claude-s1/002.md"]


def test_another_projects_conversations_stay_out(source: Source, out: Export) -> None:
    # Claude's folder name for this path also starts with the covered folder's.
    other = source.checkout.with_name("widget-client")
    claude(other, "s2", [said("user", LONG, "2026-03-01", other)])
    grok_other = Path.home() / ".grok/sessions" / quote(str(other), safe="") / "g2"
    write_lines(grok_other / "chat_history.jsonl", [{"type": "user", "content": LONG}])
    talks.export(source, out)
    assert not out.counts["talks"]


def test_who_spoke_is_told_apart(source: Source, out: Export) -> None:
    cwd = source.checkout
    claude(
        cwd,
        "s3",
        [
            said("user", f"[session message · from x] {LONG}", "2026-03-01", cwd),
            said("user", f"This session is being continued. {LONG}", "2026-03-01", cwd),
            said("user", LONG, "2026-03-01", cwd),
        ],
    )
    talks.export(source, out)
    found = entries(out)
    assert "**Automated:**" in found["claude-s3/000.md"]
    assert 'by: "agent"' in found["claude-s3/000.md"]
    assert "**Summary:**" in found["claude-s3/001.md"]
    assert 'by: "you"' in found["claude-s3/002.md"]


def test_sessions_that_only_write_a_commit_message_are_dropped(source: Source, out: Export) -> None:
    cwd = source.checkout
    claude(
        cwd, "s4", [said("user", f"OUTPUT ONLY THE RAW COMMIT MESSAGE {LONG}", "2026-03-01", cwd)]
    )
    talks.export(source, out)
    assert not out.counts["talks"]


def test_grok_prompts_take_their_dates_from_the_update_log(source: Source, out: Export) -> None:
    folder = Path.home() / ".grok/sessions" / quote(str(source.checkout), safe="") / "g1"
    second = "And the second question, which came days later, is about the valve itself."
    write_lines(
        folder / "chat_history.jsonl",
        [
            {"type": "system", "content": "You are Grok"},
            {"type": "user", "content": f"<user_query>{LONG}</user_query>"},
            {"type": "assistant", "content": "Worn seal."},
            {"type": "user", "content": "hidden", "synthetic_reason": "x"},
            {"type": "user", "content": f"<user_query>{second}</user_query>"},
        ],
    )
    chunk = {"sessionUpdate": "user_message_chunk"}
    write_lines(
        folder / "updates.jsonl",
        [
            {"timestamp": 1772366400, "params": {"update": {**chunk, "content": {"text": LONG}}}},
            {"timestamp": 1772798400, "params": {"update": {**chunk, "content": {"text": second}}}},
        ],
    )
    (folder / "summary.json").write_text(
        json.dumps({"created_at": "2026-03-01T12:00:00Z", "generated_title": "Pump leak"})
    )
    talks.export(source, out)
    found = entries(out)
    assert "# Pump leak" in found["grok-g1/000.md"]
    assert 'date: "2026-03-01"' in found["grok-g1/000.md"]
    assert 'date: "2026-03-06"' in found["grok-g1/001.md"]
    assert "hidden" not in "".join(found.values())


def test_grok_subagents_are_dropped(source: Source, out: Export) -> None:
    folder = Path.home() / ".grok/sessions" / quote(str(source.checkout), safe="") / "g3"
    write_lines(
        folder / "chat_history.jsonl",
        [
            {"type": "system", "content": "You are a Grok Build subagent"},
            {"type": "user", "content": LONG},
        ],
    )
    talks.export(source, out)
    assert not out.counts["talks"]


def test_opencode_reads_top_level_sessions_of_the_folder(source: Source, out: Export) -> None:
    path = Path.home() / ".local/share/opencode/opencode.db"
    path.parent.mkdir(parents=True)
    with sqlite3.connect(path) as db:
        db.executescript(
            "create table session_v2(id, title, time_created, directory, parent_id);"
            "create table session_message(session_id, type, time_created, data, seq);"
            "create table message(id, data); create table part(session_id, message_id,"
            " time_created, data);"
        )
        here, elsewhere = str(source.checkout), str(source.checkout.with_name("other"))
        ms = 1772366400000
        db.executemany(
            "insert into session_v2 values (?,?,?,?,?)",
            [
                ("o1", "Leak", ms, here, None),
                ("o2", "x", ms, elsewhere, None),
                ("o3", "x", ms, here, "o1"),
            ],
        )
        answer = json.dumps({"content": [{"type": "text", "text": "Worn seal."}]})
        for sid in ("o1", "o2", "o3"):
            db.execute(
                "insert into session_message values (?,?,?,?,1)",
                (sid, "user", ms, json.dumps({"text": LONG})),
            )
            db.execute(
                "insert into session_message values (?,?,?,?,2)", (sid, "assistant", ms, answer)
            )
    talks.export(source, out)
    found = entries(out)
    assert list(found) == ["opencode-o1/000.md"]
    assert "**Agent:** Worn seal." in found["opencode-o1/000.md"]


def test_antigravity_adds_the_plan_it_wrote(source: Source, out: Export) -> None:
    home = Path.home() / ".gemini/antigravity-cli"
    prompt = {"workspace": str(source.checkout), "conversationId": "a1", "timestamp": 1772366400}
    write_lines(home / "history.jsonl", [{**prompt, "display": LONG}])
    (home / "brain/a1").mkdir(parents=True)
    (home / "brain/a1/implementation_plan.md").write_text("Swap the seal")
    talks.export(source, out)
    assert "**Agent:** Swap the seal" in entries(out)["antigravity-a1/000.md"]


def test_an_expired_sessions_prompts_are_kept_but_never_replace_its_transcript(
    source: Source, out: Export
) -> None:
    history = Path.home() / ".claude/history.jsonl"
    prompt = {"project": str(source.checkout), "timestamp": 1772366400000, "display": LONG}
    write_lines(history, [{**prompt, "sessionId": "gone"}, {**prompt, "sessionId": "exported"}])
    (source.corpus / "talks/claude-exported").mkdir(parents=True)
    talks.export(source, out)
    assert list(entries(out)) == ["claude-gone/000.md"]


def test_an_unreadable_store_is_reported_and_the_others_still_read(
    source: Source, out: Export, capsys: pytest.CaptureFixture[str]
) -> None:
    path = Path.home() / ".local/share/opencode/opencode.db"
    path.parent.mkdir(parents=True)
    path.write_text("not a database, and long enough that sqlite looks at its header" * 3)
    claude(source.checkout, "s5", [said("user", LONG, "2026-03-01", source.checkout)])
    talks.export(source, out)
    assert list(entries(out)) == ["claude-s5/000.md"]
    assert "OpenCode" in capsys.readouterr().err


def test_agent_memory_becomes_notes(source: Source, out: Export) -> None:
    name = claude_folder_name(str(source.checkout))
    note = Path.home() / ".claude/projects" / name / "memory/seal-size.md"
    note.parent.mkdir(parents=True)
    note.write_text("Seals are 4mm.")
    talks.export(source, out)
    [entry] = (out.root / "notes").iterdir()
    assert "Seals are 4mm." in entry.read_text()
