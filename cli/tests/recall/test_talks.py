from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from typing import Any
from urllib.parse import quote

import pytest

from dotcli.ai import history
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


def entries(out: Export) -> dict[str, list[str]]:
    """The entries of each conversation, by day."""
    return {
        str(folder.relative_to(out.root / "talks")): [
            p.read_text() for p in sorted(folder.glob("*.md"))
        ]
        for folder in sorted((out.root / "talks").glob("*"))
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
    first, last = found["claude-s1"]
    assert "**You:** Please work out" in first
    assert "**Agent:** The seal is worn." in first
    assert "ignore me" not in first
    assert "Side work" not in first
    assert 'date: "2026-03-01"' in first
    assert 'ticket: "widget#42"' in first
    assert 'date: "2026-03-04"' in last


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
    by_speaker = {re.findall(r"\*\*(\w+):", text)[0]: text for text in found["claude-s3"]}
    assert set(by_speaker) == {"Automated", "Summary", "You"}
    assert 'by: "agent"' in by_speaker["Automated"]
    assert 'by: "you"' in by_speaker["You"]


def test_sessions_that_only_write_a_commit_message_are_dropped(source: Source, out: Export) -> None:
    cwd = source.checkout
    claude(
        cwd, "s4", [said("user", f"OUTPUT ONLY THE RAW COMMIT MESSAGE {LONG}", "2026-03-01", cwd)]
    )
    talks.export(source, out)
    assert not out.counts["talks"]


def grok(source: Source, name: str, chat: list[dict[str, Any]]) -> Path:
    folder = Path.home() / ".grok/sessions" / quote(str(source.checkout), safe="") / name
    write_lines(folder / "chat_history.jsonl", chat)
    summary = {"created_at": "2026-03-01T12:00:00Z", "generated_title": "Pump leak"}
    (folder / "summary.json").write_text(json.dumps(summary))
    return folder


def test_grok_is_read_from_the_log_that_compaction_leaves_whole(
    source: Source, out: Export
) -> None:
    second = "And the second question, which came days later, is about the valve itself."
    compacted = [
        {"type": "system", "content": "You are Grok"},
        {"type": "user", "content": "Summary of the conversation so far", "synthetic_reason": "x"},
        {"type": "user", "content": f"<user_query>{second}</user_query>"},
    ]
    folder = grok(source, "g1", compacted)

    def update(kind: str, text: str, at: int) -> dict[str, Any]:
        content = {"sessionUpdate": kind, "content": {"type": "text", "text": text}}
        return {"timestamp": at, "params": {"update": content}}

    write_lines(
        folder / "updates.jsonl",
        [
            update("user_message_chunk", LONG, 1772366400),
            update("agent_thought_chunk", "hmm", 1772366400),
            update("agent_message_chunk", "Worn seal.", 1772366401),
            update("user_message_chunk", second, 1772798400),
        ],
    )
    talks.export(source, out)
    first, last = entries(out)["grok-g1"]
    assert "# Pump leak" in first
    assert "**You:** Please work out" in first
    assert "**Agent:** Worn seal." in first
    assert 'date: "2026-03-01"' in first
    assert 'date: "2026-03-06"' in last
    assert "hmm" not in first


def test_grok_sessions_without_that_log_are_read_from_the_chat(source: Source, out: Export) -> None:
    grok(
        source,
        "g2",
        [
            {"type": "user", "content": f"<user_query>{LONG}</user_query>"},
            {"type": "assistant", "content": "Worn seal."},
            {"type": "user", "content": "hidden", "synthetic_reason": "x"},
        ],
    )
    talks.export(source, out)
    [entry] = entries(out)["grok-g2"]
    assert "**Agent:** Worn seal." in entry
    assert 'date: "2026-03-01"' in entry
    assert "hidden" not in entry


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
            "create table session_message(id, session_id, type, time_created, data, seq);"
            "create table message(id, data); create table part(session_id, message_id,"
            " time_created, data);"
            "create table session_part(message_id, session_id, ordinal, type, data);"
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
                "insert into session_message values (?,?,?,?,?,1)",
                (f"{sid}-1", sid, "user", ms, json.dumps({"text": LONG})),
            )
            db.execute(
                "insert into session_message values (?,?,?,?,?,2)",
                (f"{sid}-2", sid, "assistant", ms, answer),
            )
        # Newer versions leave the message empty and keep its content in parts.
        db.execute(
            "insert into session_message values ('o1-3','o1','assistant',?,?,3)",
            (ms, json.dumps({"content": []})),
        )
        for n, part in enumerate(
            (
                {"type": "reasoning", "text": "hmm"},
                {"type": "text", "text": "Seal swapped."},
                {"type": "text", "text": "No more leak."},
            )
        ):
            db.execute(
                "insert into session_part values ('o1-3','o1',?,?,?)",
                (n, part["type"], json.dumps(part)),
            )
    talks.export(source, out)
    found = entries(out)
    assert list(found) == ["opencode-o1"]
    [entry] = found["opencode-o1"]
    assert "**Agent:** Worn seal." in entry
    assert "**Agent:** Seal swapped.\nNo more leak." in entry
    assert "hmm" not in entry


def test_antigravity_adds_the_plan_it_wrote(source: Source, out: Export) -> None:
    home = Path.home() / ".gemini/antigravity-cli"
    prompt = {"workspace": str(source.checkout), "conversationId": "a1", "timestamp": 1772366400}
    write_lines(home / "history.jsonl", [{**prompt, "display": LONG}])
    (home / "brain/a1").mkdir(parents=True)
    (home / "brain/a1/implementation_plan.md").write_text("Swap the seal")
    talks.export(source, out)
    assert "**Agent:** Swap the seal" in entries(out)["antigravity-a1"][0]


def agent_host(
    source: Source, store: str, sid: str, *, title: str | None = "Pump leak", at: str = ""
) -> Path:
    """A session of the store Grok's desktop app and newer terminal versions share."""
    folder = Path.home() / ".grok" / store / "sessions" / sid
    folder.mkdir(parents=True)
    meta = {"workspacePaths": [at or str(source.checkout)], "createdAtMs": 1772366400000}
    (folder / "meta.json").write_text(json.dumps(meta | ({"title": title} if title else {})))
    return folder


def asked(text: str, day: str = "Friday, Mar 6, 2026") -> dict[str, Any]:
    stamp = f"<timestamp>{day}, 9:02 PM (UTC-5)</timestamp>"
    return {"role": "user", "content": f"{stamp}\n<user_query>\n{text}\n</user_query>"}


def answered(text: str) -> dict[str, Any]:
    call = {"type": "tool-call", "toolName": "Read"}
    thought = {"type": "reasoning", "text": "hmm"}
    return {"role": "assistant", "content": [thought, {"type": "text", "text": text}, call]}


def prompt_list(folder: Path, messages: list[dict[str, Any]], order: list[int]) -> None:
    """The session's database: messages by hash, and the order they were sent in."""
    with sqlite3.connect(folder / "session.sqlite") as db:
        db.execute("create table cursorDiskKV(key text unique, value blob)")
        for n, message in enumerate(messages):
            row = (f"agentKv:blob:{bytes([n] * 32).hex()}", json.dumps(message).encode())
            db.execute("insert into cursorDiskKV values (?,?)", row)
        for at, n in enumerate(order):
            row = (f"agentHost:prompt:{at:012}", bytes([n] * 32))
            db.execute("insert into cursorDiskKV values (?,?)", row)


def host_transcript(store: str, sid: str, messages: list[dict[str, Any]]) -> None:
    lines = [
        {"role": m["role"], "message": {"content": [{"type": "text", "text": m["content"]}]}}
        for m in messages
    ]
    project = Path.home() / ".grok" / store / "projects/some-folder"
    write_lines(project / "agent-transcripts" / sid / f"{sid}.jsonl", lines)


def test_grok_desktop_is_read_in_the_order_of_its_prompt_list(source: Source, out: Export) -> None:
    second = "And the second question, which came a day later, is about the valve itself."
    messages = [
        answered("Worn seal."),
        {"role": "user", "content": "<user_info>Shell: bash</user_info>"},
        asked(second, "Saturday, Mar 7, 2026"),
        asked(LONG),
        {"role": "tool", "content": [{"type": "text", "text": "file contents"}]},
    ]
    # Compaction sends the first prompt again.
    prompt_list(agent_host(source, "agent-host-daemon", "d1"), messages, [1, 3, 4, 0, 3, 2])
    talks.export(source, out)
    found = entries(out)
    assert list(found) == ["grok-desktop-d1"]
    first, last = found["grok-desktop-d1"]
    assert "# Pump leak" in first
    assert "**You:** Please work out" in first
    assert "**Agent:** Worn seal." in first
    assert 'date: "2026-03-06"' in first
    assert 'date: "2026-03-07"' in last
    for noise in ("hmm", "file contents", "Shell: bash", "9:02 PM"):
        assert noise not in first + last


def test_grok_terminal_sessions_without_a_prompt_list_are_read_from_the_transcript(
    source: Source, out: Export
) -> None:
    prompt_list(agent_host(source, "agent-host", "t1"), [asked(LONG)], [])
    host_transcript(
        "agent-host", "t1", [asked(LONG), {"role": "assistant", "content": "Worn seal."}]
    )
    typed = {"session_id": "t1", "prompt": LONG, "timestamp": "2026-03-06T12:00:00Z"}
    log = Path.home() / ".grok/sessions" / quote(str(source.checkout), safe="")
    write_lines(log / "prompt_history.jsonl", [typed])
    talks.export(source, out)
    [entry] = entries(out)["grok-t1"]
    assert "**Agent:** Worn seal." in entry


def test_grok_desktop_subagents_and_other_projects_stay_out(source: Source, out: Export) -> None:
    for sid, title, at in (("sub", None, ""), ("other", "Leak", "/elsewhere")):
        folder = agent_host(source, "agent-host-daemon", sid, title=title, at=at)
        prompt_list(folder, [asked(LONG)], [0])
    talks.export(source, out)
    assert not out.counts["talks"]


def test_antigravity_is_read_from_its_transcript(source: Source, out: Export) -> None:
    home = Path.home() / ".gemini/antigravity-cli"
    prompt = {"workspace": str(source.checkout), "conversationId": "a2", "timestamp": 1772366400}
    write_lines(home / "history.jsonl", [{**prompt, "display": "only the last prompt"}])

    def step(kind: str, content: str, **fields: Any) -> dict[str, Any]:
        return {"type": kind, "content": content, "created_at": "2026-03-06T12:00:00Z", **fields}

    extra = "<ADDITIONAL_METADATA>local time</ADDITIONAL_METADATA>"
    write_lines(
        home / "brain/a2/.system_generated/logs/transcript_full.jsonl",
        [
            step("USER_INPUT", f"<USER_REQUEST>\n{LONG}\n</USER_REQUEST>\n{extra}"),
            step("GENERIC", "file contents"),
            step("PLANNER_RESPONSE", "Worn seal.", thinking="hmm"),
            step("SYSTEM_MESSAGE", "a reminder"),
        ],
    )
    (home / "brain/a2/implementation_plan.md").write_text("Swap the seal")
    talks.export(source, out)
    [entry] = entries(out)["antigravity-a2"]
    assert "**You:** Please work out" in entry
    assert "**Agent:** Worn seal." in entry
    assert "**Agent:** Swap the seal" in entry
    assert 'date: "2026-03-06"' in entry
    for noise in ("local time", "file contents", "hmm", "a reminder"):
        assert noise not in entry


def test_topsoil_reads_legacy_and_scoped_sessions(source: Source, out: Export) -> None:
    cwd = source.checkout
    encoded = history.topsoil_encode_cwd(str(cwd))
    session: dict[str, Any] = {
        "id": "ts1",
        "cwd": str(cwd),
        "updatedAt": 1772366400000,
        "title": "Pump leak",
        "messages": [
            {
                "role": "user",
                "parts": [
                    {"type": "text", "text": LONG},
                    {"type": "toolUse", "name": "read_file", "input": {}},
                ],
            },
            {
                "role": "assistant",
                "parts": [
                    {"type": "reasoning", "text": "hmm"},
                    {"type": "text", "text": "Worn seal."},
                ],
            },
        ],
    }
    legacy = Path.home() / ".topsoil/sessions"
    (legacy / "id").mkdir(parents=True)
    (legacy / "id/ts1.json").write_text(json.dumps(session))
    (legacy / f"{encoded}.json").write_text(json.dumps(session))
    talks.export(source, out)
    found = entries(out)
    assert list(found) == ["topsoil-ts1"]
    [entry] = found["topsoil-ts1"]
    assert "**You:** Please work out" in entry
    assert "**Agent:** Worn seal." in entry
    assert "hmm" not in entry
    assert "Pump leak" in entry

    for path in legacy.rglob("*.json"):
        path.unlink()
    scoped = Path.home() / ".topsoil/scopes/user-a/sessions/id"
    scoped.mkdir(parents=True)
    (scoped / "ts2.json").write_text(json.dumps({**session, "id": "ts2", "title": "Scoped"}))
    talks.export(source, out)
    assert "topsoil-ts2" in entries(out)


def test_an_expired_sessions_prompts_are_kept_but_never_replace_its_transcript(
    source: Source, out: Export
) -> None:
    history = Path.home() / ".claude/history.jsonl"
    prompt = {"project": str(source.checkout), "timestamp": 1772366400000, "display": LONG}
    write_lines(history, [{**prompt, "sessionId": "gone"}, {**prompt, "sessionId": "exported"}])
    (source.corpus / "talks/claude-exported").mkdir(parents=True)
    talks.export(source, out)
    assert list(entries(out)) == ["claude-gone"]


def test_an_unreadable_store_is_reported_and_the_others_still_read(
    source: Source, out: Export, capsys: pytest.CaptureFixture[str]
) -> None:
    path = Path.home() / ".local/share/opencode/opencode.db"
    path.parent.mkdir(parents=True)
    path.write_text("not a database, and long enough that sqlite looks at its header" * 3)
    claude(source.checkout, "s5", [said("user", LONG, "2026-03-01", source.checkout)])
    talks.export(source, out)
    assert list(entries(out)) == ["claude-s5"]
    assert "opencode" in capsys.readouterr().err


def test_one_unreadable_conversation_costs_only_itself(
    source: Source, out: Export, capsys: pytest.CaptureFixture[str]
) -> None:
    cwd = source.checkout
    broken = said("user", LONG, "2026-03-01", cwd)
    claude(cwd, "s6", [{**broken, "timestamp": "yesterday"}])
    claude(cwd, "s7", [said("user", f"{LONG} \ud83d", "2026-03-01", cwd)])
    talks.export(source, out)
    assert list(entries(out)) == ["claude-s7"]
    assert "s6" in capsys.readouterr().err


def test_an_exchange_keeps_its_name_when_earlier_ones_are_gone(
    source: Source, tmp_path: Path
) -> None:
    cwd = source.checkout
    turns = [said("user", f"{n} {LONG}", f"2026-03-0{n}", cwd) for n in (1, 2, 3)]

    def names(root: str) -> list[str]:
        out = Export(tmp_path / root, source.repos)
        talks.export(source, out)
        return sorted(p.name for p in (out.root / "talks/claude-s8").iterdir())

    path = claude(cwd, "s8", turns)
    whole = names("whole")
    write_lines(path, turns[1:])
    assert names("cut") == whole[1:]


def test_a_repeated_prompt_gets_an_entry_each_time(source: Source, out: Export) -> None:
    cwd = source.checkout
    claude(cwd, "s9", [said("user", LONG, "2026-03-01", cwd)] * 2)
    talks.export(source, out)
    assert len(entries(out)["claude-s9"]) == 2


def test_a_nested_projects_conversations_are_only_its_own(
    configure: Configure, source: Source, out: Export, tmp_path: Path
) -> None:
    inner = configure("inner", "checkout: ~/code/widget/inner\nrepos: [acme/inner]\n")
    inner.checkout.mkdir()
    claude(inner.checkout, "s10", [said("user", LONG, "2026-03-01", inner.checkout)])
    talks.export(source, out)
    assert not out.counts["talks"]
    own = Export(tmp_path / "inner", inner.repos)
    talks.export(inner, own)
    assert list(entries(own)) == ["claude-s10"]


def test_agent_memory_becomes_notes(source: Source, out: Export) -> None:
    name = claude_folder_name(str(source.checkout))
    note = Path.home() / ".claude/projects" / name / "memory/seal-size.md"
    note.parent.mkdir(parents=True)
    note.write_text("Seals are 4mm.")
    talks.export(source, out)
    [entry] = (out.root / "notes").iterdir()
    assert "Seals are 4mm." in entry.read_text()
