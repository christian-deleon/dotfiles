"""Conversations held in a project's folders with Claude Code, Grok, OpenCode and
Antigravity: one entry per prompt with everything answered to it. Tool calls and their
output, subagents and the harnesses' own injected text are left out."""

from __future__ import annotations

import json
import re
import sqlite3
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, cast
from urllib.parse import unquote

from dotcli.ai import history
from dotcli.core import ui
from dotcli.recall.config import Source
from dotcli.recall.entries import Export

type Json = dict[str, Any]
type Turn = tuple[str, str, str | None]
"""Who spoke, what they said, and the day."""

_INJECTED = re.compile(
    r"<(rules|diff|diffstat|always_applied_workspace_rules|agent_skills|system-reminder"
    r"|user_info|git_status|command-\w+|local-command-\w+|task-notification"
    r"|environment_context|pasted_content)[^>]*>.*?</\1>",
    re.DOTALL,
)
_COMMIT_BOT = re.compile(
    r"OUTPUT ONLY THE RAW COMMIT MESSAGE"
    r"|Write a summary of this branch's changes as a commit message"
    r"|Write a commit message for the combined effect"
)
_AUTOMATED = re.compile(
    r"\s*(?:\[session message|Another Claude session sent|Base directory for this skill"
    r"|## Task\b|Caveat: The messages below|\[Request interrupted)"
)
_CONTINUED = "This session is being continued"
_SHORT_EXCHANGE = 150
_SHORT_PROMPT = 40


@dataclass
class Talk:
    harness: str
    session: str
    turns: list[Turn]
    title: str | None = None
    branch: str | None = None


@dataclass
class _Exchange:
    day: str | None
    turns: list[tuple[str, str]] = field(default_factory=list[tuple[str, str]])

    @property
    def yours(self) -> bool:
        return any(who == "You" for who, _ in self.turns)

    @property
    def worth_keeping(self) -> bool:
        if sum(len(text) for _, text in self.turns) >= _SHORT_EXCHANGE:
            return True
        return any(who == "You" and len(text) > _SHORT_PROMPT for who, text in self.turns)


def _speaker(who: str, text: str) -> str:
    if who == "Agent":
        return who
    if text.lstrip().startswith(_CONTINUED):
        return "Summary"
    return "Automated" if _AUTOMATED.match(text) else "You"


def _exchanges(turns: Iterable[Turn]) -> list[_Exchange]:
    found: list[_Exchange] = []
    for role, raw, day in turns:
        who, text = _speaker(role, raw), _INJECTED.sub("", raw).strip()
        if who == "Agent" and not text:
            continue
        if who != "Agent" or not found:
            found.append(_Exchange(day))
        if text:
            found[-1].turns.append((who, text))
    return found


def _write(talk: Talk, out: Export) -> None:
    if any(_COMMIT_BOT.search(text) for _, text, _ in talk.turns[:3]):
        return
    found = _exchanges(talk.turns)
    said = [turn for exchange in found for turn in exchange.turns]
    opening = next((t for who, t in said if who == "You" and len(t) > 15), None)
    title = (talk.title or opening or (said[0][1] if said else ""))[:90]
    issue = re.search(r"/(\d+)-", talk.branch or "")
    for index, exchange in enumerate(found):
        if not exchange.worth_keeping:
            continue
        meta = {
            "kind": "conversation",
            "harness": talk.harness,
            "date": exchange.day or talk.turns[0][2],
            "by": "you" if exchange.yours else "agent",
            "ticket": f"{out.main}#{int(issue[1])}" if issue else None,
        }
        text = "\n\n".join(f"**{who}:** {text}" for who, text in exchange.turns)
        out.write(f"talks/{talk.harness}-{talk.session[:36]}/{index:03d}", meta, title, text)


def _lines(path: Path) -> Iterator[Json]:
    """The JSON objects of a JSONL file; a line cut short by a running session is skipped."""
    try:
        handle = path.open(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return
    with handle:
        for line in handle:
            try:
                item: object = json.loads(line)
            except ValueError:
                continue
            if isinstance(item, dict):
                yield cast(Json, item)


def _object(path: Path) -> Json:
    """The object in a JSON file; empty when it is missing or unreadable."""
    try:
        item: object = json.loads(path.read_text())
    except OSError, ValueError:
        return {}
    return cast(Json, item) if isinstance(item, dict) else {}


def _inner(item: Json, key: str) -> Json:
    """``item[key]`` when it is an object, else an empty one."""
    inner: object = item.get(key)
    return cast(Json, inner) if isinstance(inner, dict) else {}


def _day(stamp: str | None) -> str | None:
    return datetime.fromisoformat(stamp).astimezone().date().isoformat() if stamp else None


def _day_of(seconds: float) -> str:
    """The day of a Unix time in seconds, or in milliseconds when it is too large for that."""
    return date.fromtimestamp(seconds / 1000 if seconds > 1e11 else seconds).isoformat()


def _text(content: object) -> str:
    if isinstance(content, str):
        return content
    parts = cast(list[Any], content) if isinstance(content, list) else []
    blocks = [cast(Json, p) for p in parts if isinstance(p, dict)]
    return "\n".join(b.get("text") or "" for b in blocks if b.get("type") == "text")


def _role(kind: str) -> str:
    return "You" if kind == "user" else "Agent"


def _claude_folders(source: Source) -> list[Path]:
    """Folders whose name could be one of the project's; their transcripts say which are."""
    names = tuple(history.claude_folder_name(str(f)) for f in source.folders)
    projects = history.claude_home() / "projects"
    return [p for p in sorted(projects.glob("*")) if p.name.startswith(names)]


def _claude(source: Source) -> Iterator[Talk]:
    for folder in _claude_folders(source):
        for file in sorted(folder.glob("*.jsonl")):
            turns: list[Turn] = []
            cwd = branch = None
            for item in _lines(file):
                if cwd is None and (cwd := item.get("cwd")) and not source.covers(cwd):
                    turns = []
                    break
                if branch is None and item.get("gitBranch") not in (None, "", "HEAD", "main"):
                    branch = item["gitBranch"]
                kind = item.get("type")
                if kind not in ("user", "assistant"):
                    continue
                if item.get("isSidechain") or item.get("isMeta"):
                    continue
                if text := _text(_inner(item, "message").get("content")):
                    turns.append((_role(kind), text, _day(item.get("timestamp"))))
            if turns and cwd:
                yield Talk("claude", file.stem, turns, branch=branch)


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _grok_prompt_days(session: Path) -> list[tuple[str, str]]:
    """The start of each typed prompt and its day; the chat history itself has no dates."""
    found: list[tuple[str, str]] = []
    for item in _lines(session / "updates.jsonl"):
        update = _inner(_inner(item, "params"), "update")
        if update.get("sessionUpdate") == "user_message_chunk":
            text = _squash(_inner(update, "content").get("text") or "")[:40]
            if text:
                found.append((text, _day_of(int(item["timestamp"]))))
    return found


def _grok(source: Source) -> Iterator[Talk]:
    for chat in sorted(history.grok_sessions().glob("*/*/chat_history.jsonl")):
        session = chat.parent
        if not source.covers(unquote(session.parent.name)):
            continue
        summary = _object(session / "summary.json")
        stamps = _grok_prompt_days(session)
        day = _day(summary.get("created_at"))
        turns: list[Turn] = []
        for item in _lines(chat):
            kind = item.get("type")
            if kind == "system" and "You are a Grok Build subagent" in str(item.get("content")):
                turns = []
                break
            if item.get("synthetic_reason") or kind not in ("user", "assistant"):
                continue
            text = _text(item.get("content"))
            typed = re.search(r"<user_query>(.*?)</user_query>", text, re.DOTALL)
            text = _INJECTED.sub("", typed[1] if typed else text).strip()
            if not text:
                continue
            if kind == "user":
                flat = _squash(text)
                hit = next((i for i, (t, _) in enumerate(stamps) if flat.startswith(t)), None)
                if hit is not None:
                    day = stamps[hit][1]
                    stamps = stamps[hit + 1 :]
            turns.append((_role(kind), text, day))
        if turns:
            title = summary.get("generated_title") or summary.get("session_summary")
            yield Talk("grok", session.name, turns, title, summary.get("head_branch"))


def _opencode(source: Source) -> Iterator[Talk]:
    path = Path.home() / ".local/share/opencode/opencode.db"
    if not path.exists():
        return
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        sessions = db.execute(
            "select id, title, directory from session_v2 where parent_id is null order by id"
        ).fetchall()
        for session, title, folder in sessions:
            if not source.covers(folder or ""):
                continue
            turns: list[Turn] = []
            for kind, at, raw in db.execute(
                "select type, time_created, data from session_message"
                " where session_id = ? and type in ('user', 'assistant') order by seq",
                (session,),
            ):
                data = json.loads(raw)
                text = (data.get("text") or "") if kind == "user" else _text(data.get("content"))
                turns.append((_role(kind), text, _day_of(at)))
            # Sessions from before OpenCode's v2 store have only the older tables.
            if not turns:
                for role, at, raw in db.execute(
                    "select json_extract(m.data, '$.role'), p.time_created, p.data"
                    " from part p join message m on m.id = p.message_id"
                    " where p.session_id = ? order by p.time_created",
                    (session,),
                ):
                    data = json.loads(raw)
                    if data.get("type") == "text" and not data.get("synthetic"):
                        turns.append((_role(role), data["text"], _day_of(at)))
            if any(who == "You" for who, _, _ in turns):
                yield Talk("opencode", session, turns, title)
    finally:
        db.close()


def _antigravity(source: Source) -> Iterator[Talk]:
    """Its conversations are stored in a private binary form, so this has the typed prompts
    and the plan and walkthrough documents the agent wrote."""
    home = Path.home() / ".gemini/antigravity-cli"
    turns: defaultdict[str, list[Turn]] = defaultdict(list)
    for item in _lines(home / "history.jsonl"):
        session = item.get("conversationId")
        typed = item.get("type") != "slash_command"
        if session and typed and source.covers(item.get("workspace") or ""):
            day = _day_of(item.get("timestamp") or 0)
            turns[session].append(("You", item.get("display") or "", day))
    for session, said in turns.items():
        for name in ("implementation_plan.md", "walkthrough.md"):
            document = home / "brain" / session / name
            if document.exists():
                said.append(("Agent", document.read_text(errors="replace"), said[-1][2]))
        yield Talk("antigravity", session, said)


def _typed_prompts(source: Source) -> Iterator[Talk]:
    """What was typed in every Claude and Grok session, from the logs that outlive the
    transcripts."""
    turns: defaultdict[tuple[str, str], list[Turn]] = defaultdict(list)
    for item in _lines(history.claude_home() / "history.jsonl"):
        if item.get("sessionId") and source.covers(item.get("project") or ""):
            turn = ("You", item.get("display") or "", _day_of(item.get("timestamp") or 0))
            turns["claude", item["sessionId"]].append(turn)
    for log in sorted(history.grok_sessions().glob("*/prompt_history.jsonl")):
        if not source.covers(unquote(log.parent.name)):
            continue
        for item in _lines(log):
            if item.get("session_id") and item.get("is_bash") not in (True, "true"):
                turn = ("You", item.get("prompt") or "", _day(item.get("timestamp")))
                turns["grok", item["session_id"]].append(turn)
    for (harness, session), said in turns.items():
        yield Talk(harness, session, said)


def _notes(source: Source, folders: set[str], out: Export) -> None:
    """Claude's memory files. ``folders`` are the transcript folders known to be the
    project's: a folder's name alone can stand for another path."""
    own = {history.claude_folder_name(str(f)) for f in source.folders}
    for name in sorted(own | folders):
        for file in sorted((history.claude_home() / "projects" / name / "memory").glob("*.md")):
            meta = {"kind": "memory", "by": "agent", "date": _day_of(file.stat().st_mtime)}
            text = file.read_text(errors="replace")
            out.write(f"notes/{name}-{file.stem}", meta, f"Agent memory: {file.stem}", text)


def export(source: Source, out: Export) -> None:
    """Write every conversation. A harness whose store cannot be read is reported and
    skipped: ``merge`` keeps what earlier exports had of it."""
    readers: dict[str, Callable[[Source], Iterator[Talk]]] = {
        "Claude Code": _claude,
        "Grok": _grok,
        "OpenCode": _opencode,
        "Antigravity": _antigravity,
    }
    known = {p.name for p in (source.corpus / "talks").glob("*")}
    for name, read in readers.items():
        try:
            for talk in read(source):
                known.add(f"{talk.harness}-{talk.session[:36]}")
                _write(talk, out)
        except (OSError, sqlite3.Error, ValueError, KeyError, TypeError) as err:
            ui.warn(f"could not read all {name} conversations: {err}")
    for talk in _typed_prompts(source):
        if f"{talk.harness}-{talk.session[:36]}" not in known:
            _write(talk, out)
    folders = {
        folder.name
        for folder in _claude_folders(source)
        if any((out.root / "talks" / f"claude-{f.stem}").exists() for f in folder.glob("*.jsonl"))
    }
    _notes(source, folders, out)
