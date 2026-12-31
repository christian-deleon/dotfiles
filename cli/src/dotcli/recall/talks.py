"""Conversations held in a project's folders with Claude Code, Grok, OpenCode,
Antigravity and Topsoil, in the terminal or a desktop app: one entry per prompt with
everything answered to it. Tool calls and their output, subagents and the harnesses' own
injected text are left out."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from datetime import date, datetime
from functools import partial
from itertools import chain
from pathlib import Path
from typing import Any, cast
from urllib.parse import unquote

from dotcli.ai import history
from dotcli.core import ui
from dotcli.recall.config import Source, owns
from dotcli.recall.entries import Export

type Json = dict[str, Any]
type Turn = tuple[str, str, str | None]
"""Who spoke, what they said, and the day."""
type Mine = Callable[[str | Path], bool]
"""Whether a folder is the project's."""
type Found = tuple[str, Callable[[], Talk | None]]
"""A conversation's session, and what reads it: None when it is not the project's or not a
conversation. Read apart from being found, so that a broken one costs only itself."""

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
_ASKED = re.compile(r"<user_query>(.*?)</user_query>", re.DOTALL)
_ASKED_ON = re.compile(r"<timestamp>\w+, (\w+ \d+, \d+)")
_REQUEST = re.compile(r"<USER_REQUEST>(.*?)</USER_REQUEST>", re.DOTALL)
_AGENT_HOSTS = {"agent-host": "grok", "agent-host-daemon": "grok-desktop"}
"""Grok's newer stores, by whose sessions they hold: the terminal's and the desktop app's."""
_CONTINUED = "This session is being continued"
_UNREADABLE = (OSError, sqlite3.Error, ValueError, KeyError, TypeError, AttributeError)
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


def _folder(harness: str, session: str) -> str:
    return f"{harness}-{session[:36]}"


def _write(talk: Talk, out: Export) -> None:
    if any(_COMMIT_BOT.search(text) for _, text, _ in talk.turns[:3]):
        return
    found = _exchanges(talk.turns)
    said = [turn for exchange in found for turn in exchange.turns]
    opening = next((t for who, t in said if who == "You" and len(t) > 15), None)
    title = (talk.title or opening or (said[0][1] if said else ""))[:90]
    issue = re.search(r"/(\d+)-", talk.branch or "")
    names: Counter[str] = Counter()
    for exchange in found:
        if not exchange.worth_keeping:
            continue
        day = exchange.day or talk.turns[0][2]
        # Not numbered: a compacted transcript starts later, and its first exchange would
        # overwrite the conversation's real first one.
        start = hashlib.sha256(exchange.turns[0][1].encode(errors="replace")).hexdigest()[:10]
        name = f"{day or 'undated'}-{start}"
        names[name] += 1
        if names[name] > 1:
            name = f"{name}-{names[name]}"
        meta = {
            "kind": "conversation",
            "harness": talk.harness,
            "date": day,
            "by": "you" if exchange.yours else "agent",
            "ticket": f"{out.main}#{int(issue[1])}" if issue else None,
        }
        text = "\n\n".join(f"**{who}:** {text}" for who, text in exchange.turns)
        out.write(f"talks/{_folder(talk.harness, talk.session)}/{name}", meta, title, text)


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


def _claude(folders: list[Path], mine: Mine) -> Iterator[Found]:
    for folder in folders:
        for file in sorted(folder.glob("*.jsonl")):
            yield file.stem, partial(_claude_talk, file, mine)


def _claude_talk(file: Path, mine: Mine) -> Talk | None:
    turns: list[Turn] = []
    cwd = branch = None
    for item in _lines(file):
        if cwd is None and (cwd := item.get("cwd")) and not mine(cwd):
            return None
        if branch is None and item.get("gitBranch") not in (None, "", "HEAD", "main"):
            branch = item["gitBranch"]
        kind = item.get("type")
        if kind not in ("user", "assistant") or item.get("isSidechain") or item.get("isMeta"):
            continue
        if text := _text(_inner(item, "message").get("content")):
            turns.append((_role(kind), text, _day(item.get("timestamp"))))
    return Talk("claude", file.stem, turns, branch=branch) if turns and cwd else None


def _grok(mine: Mine) -> Iterator[Found]:
    for chat in sorted(history.grok_sessions().glob("*/*/chat_history.jsonl")):
        if mine(unquote(chat.parent.parent.name)):
            yield chat.parent.name, partial(_grok_talk, chat.parent)


def _grok_talk(session: Path) -> Talk | None:
    summary = _object(session / "summary.json")
    started = _day(summary.get("created_at"))
    chat: list[Turn] = []
    for item in _lines(session / "chat_history.jsonl"):
        kind = item.get("type")
        if kind == "system" and "You are a Grok Build subagent" in str(item.get("content")):
            return None
        if kind in ("user", "assistant") and not item.get("synthetic_reason"):
            text = _text(item.get("content"))
            typed = _ASKED.search(text)
            chat.append((_role(kind), typed[1] if typed else text, started))
    # Compaction rewrites the chat history and leaves the update log whole.
    turns = _grok_log(session / "updates.jsonl") or chat
    title = summary.get("generated_title") or summary.get("session_summary")
    return Talk("grok", session.name, turns, title, summary.get("head_branch")) if turns else None


def _grok_log(file: Path) -> list[Turn]:
    speakers = {"user_message_chunk": "You", "agent_message_chunk": "Agent"}
    turns: list[Turn] = []
    for item in _lines(file):
        update = _inner(_inner(item, "params"), "update")
        who = speakers.get(str(update.get("sessionUpdate")))
        if who and (text := _inner(update, "content").get("text")):
            turns.append((who, text, _day_of(int(item["timestamp"]))))
    return turns


def _agent_host_sessions(harness: str) -> Iterator[tuple[Path, Json]]:
    """The conversations in a store of Grok's agent host. Only those have a title: subagents
    and sessions nobody wrote in have none."""
    for store, holds in _AGENT_HOSTS.items():
        if holds == harness:
            for file in sorted((history.grok_home() / store / "sessions").glob("*/meta.json")):
                if (meta := _object(file)).get("title"):
                    yield file.parent, meta


def _agent_host(harness: str, mine: Mine) -> Iterator[Found]:
    for session, meta in _agent_host_sessions(harness):
        if any(mine(folder) for folder in meta.get("workspacePaths") or ()):
            yield session.name, partial(_agent_host_talk, harness, session, meta)


def _agent_host_talk(harness: str, session: Path, meta: Json) -> Talk | None:
    day = _day_of(meta.get("createdAtMs") or 0)
    turns: list[Turn] = []
    for message in _prompt_list(session) or _agent_host_transcript(session):
        role, text = message.get("role"), _text(message.get("content"))
        if role == "user" and (typed := _ASKED.findall(text)):
            if on := _ASKED_ON.search(text):
                day = datetime.strptime(on[1], "%b %d, %Y").date().isoformat()
            turns.append(("You", "\n\n".join(typed), day))
        elif role == "assistant":
            turns.append(("Agent", text, day))
    return Talk(harness, session.name, turns, meta["title"]) if turns else None


def _prompt_list(session: Path) -> list[Json]:
    """The messages in the order they were first sent. The desktop app keeps that list, and
    its transcripts miss prompts that are in it. The terminal's sessions have none."""
    path = session / "session.sqlite"
    if not path.exists():
        return []
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        sent = db.execute(
            "select value from cursorDiskKV where key like 'agentHost:prompt:%' order by key"
        ).fetchall()
        found: list[Json] = []
        # Compaction sends earlier messages again.
        for digest in dict.fromkeys(bytes(value) for (value,) in sent):
            row = db.execute(
                "select value from cursorDiskKV where key = ?", (f"agentKv:blob:{digest.hex()}",)
            ).fetchone()
            if row:
                found.append(json.loads(row[0]))
        return found
    finally:
        db.close()


def _agent_host_transcript(session: Path) -> list[Json]:
    name = f"projects/*/agent-transcripts/{session.name}/{session.name}.jsonl"
    return [
        {"role": item.get("role"), "content": _inner(item, "message").get("content")}
        for file in sorted(session.parents[1].glob(name))
        for item in _lines(file)
    ]


def _opencode(mine: Mine) -> Iterator[Found]:
    path = Path.home() / ".local/share/opencode/opencode.db"
    if not path.exists():
        return
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        sessions = db.execute(
            "select id, title, directory from session_v2 where parent_id is null order by id"
        ).fetchall()
        for session, title, folder in sessions:
            if mine(folder or ""):
                yield session, partial(_opencode_talk, db, session, title)
    finally:
        db.close()


def _opencode_talk(db: sqlite3.Connection, session: str, title: str | None) -> Talk | None:
    turns: list[Turn] = []
    # Newer versions keep an answer's content apart, and leave it empty in the message.
    parts: defaultdict[str, list[Json]] = defaultdict(list)
    for message, raw in db.execute(
        "select message_id, data from session_part"
        " where session_id = ? and type = 'text' order by message_id, ordinal",
        (session,),
    ):
        parts[message].append(json.loads(raw))
    for message, kind, at, raw in db.execute(
        "select id, type, time_created, data from session_message"
        " where session_id = ? and type in ('user', 'assistant') order by seq",
        (session,),
    ):
        data = json.loads(raw)
        if kind == "user":
            text = data.get("text") or ""
        else:
            text = _text(data.get("content") or parts[message])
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
    asked = any(who == "You" for who, _, _ in turns)
    return Talk("opencode", session, turns, title) if asked else None


def _antigravity(mine: Mine) -> Iterator[Found]:
    """The conversations in its prompt history, which subagents are not in."""
    home = Path.home() / ".gemini/antigravity-cli"
    typed: defaultdict[str, list[Json]] = defaultdict(list)
    for item in _lines(home / "history.jsonl"):
        session = item.get("conversationId")
        if session and item.get("type") != "slash_command":
            typed[session].append(item)
    for session, items in typed.items():
        if mine(items[0].get("workspace") or ""):
            yield session, partial(_antigravity_talk, home / "brain" / session, items)


def _antigravity_talk(brain: Path, typed: list[Json]) -> Talk:
    turns = _antigravity_log(brain / ".system_generated/logs/transcript_full.jsonl") or [
        ("You", i.get("display") or "", _day_of(i.get("timestamp") or 0)) for i in typed
    ]
    for name in ("implementation_plan.md", "walkthrough.md"):
        if (brain / name).exists():
            turns.append(("Agent", (brain / name).read_text(errors="replace"), turns[-1][2]))
    return Talk("antigravity", brain.name, turns)


def _topsoil_text(parts: object) -> str:
    raw = cast(list[object], parts) if isinstance(parts, list) else []
    blocks = [cast(Json, p) for p in raw if isinstance(p, dict)]
    return "\n".join(str(b.get("text") or "") for b in blocks if b.get("type") == "text")


def _topsoil_files() -> Iterator[Path]:
    seen: set[str] = set()
    for base in history.topsoil_session_bases():
        for file in [*sorted(base.glob("id/*.json")), *sorted(base.glob("*.json"))]:
            session = _object(file)
            sid = str(session.get("id") or file.stem)
            if sid in seen:
                continue
            seen.add(sid)
            yield file


def _topsoil(mine: Mine) -> Iterator[Found]:
    for file in _topsoil_files():
        session = _object(file)
        cwd = session.get("cwd")
        if isinstance(cwd, str) and mine(cwd):
            sid = str(session.get("id") or file.stem)
            yield sid, partial(_topsoil_talk, file)


def _topsoil_talk(file: Path) -> Talk | None:
    session = _object(file)
    messages = session.get("messages")
    if not isinstance(messages, list) or not messages:
        return None
    stamp = session.get("updatedAt")
    day = _day_of(stamp) if isinstance(stamp, int | float) else None
    turns: list[Turn] = []
    for raw in cast(list[object], messages):
        if not isinstance(raw, dict):
            continue
        item = cast(Json, raw)
        role = item.get("role")
        if role not in ("user", "assistant"):
            continue
        text = _topsoil_text(item.get("parts"))
        if text:
            turns.append((_role(str(role)), text, day))
    if not turns:
        return None
    title = session.get("title")
    sid = str(session.get("id") or file.stem)
    return Talk("topsoil", sid, turns, title if isinstance(title, str) else None)


def _antigravity_log(file: Path) -> list[Turn]:
    speakers = {"USER_INPUT": "You", "PLANNER_RESPONSE": "Agent"}
    turns: list[Turn] = []
    for item in _lines(file):
        who, text = speakers.get(str(item.get("type"))), item.get("content")
        if who and text:
            typed = _REQUEST.search(text) if who == "You" else None
            turns.append((who, typed[1] if typed else text, _day(item.get("created_at"))))
    return turns


def _typed() -> Iterator[tuple[str, str, str, Turn]]:
    """Every prompt typed in Claude and Grok, with its harness, session and folder, from the
    logs that outlive the transcripts."""
    for item in _lines(history.claude_home() / "history.jsonl"):
        if session := item.get("sessionId"):
            day = _day_of(item.get("timestamp") or 0)
            yield (
                "claude",
                session,
                item.get("project") or "",
                ("You", item.get("display") or "", day),
            )
    for log in sorted(history.grok_sessions().glob("*/prompt_history.jsonl")):
        folder = unquote(log.parent.name)
        for item in _lines(log):
            if item.get("session_id") and item.get("is_bash") not in (True, "true"):
                turn = ("You", item.get("prompt") or "", _day(item.get("timestamp")))
                yield "grok", item["session_id"], folder, turn


def _typed_prompts(mine: Mine) -> Iterator[Talk]:
    turns: defaultdict[tuple[str, str], list[Turn]] = defaultdict(list)
    for harness, session, folder, turn in _typed():
        if mine(folder):
            turns[harness, session].append(turn)
    for (harness, session), said in turns.items():
        yield Talk(harness, session, said)


@dataclass(frozen=True)
class Held:
    """Where a conversation was held, and what its harness noted of the repository there."""

    folder: str
    root: str | None = None
    remotes: tuple[str, ...] = ()
    commit: str | None = None


def held() -> Iterator[Held]:
    """The place of every conversation of every project, once each."""
    seen: set[tuple[str, str]] = set()
    for file in (history.claude_home() / "projects").glob("*/*.jsonl"):
        cwd = next((item["cwd"] for item in _lines(file) if item.get("cwd")), None)
        if cwd:
            seen.add(("claude", file.stem))
            yield Held(cwd)
    for file in history.grok_sessions().glob("*/*/summary.json"):
        noted = _object(file)
        seen.add(("grok", file.parent.name))
        yield Held(
            unquote(file.parent.parent.name),
            noted.get("git_root_dir"),
            tuple(url for url in noted.get("git_remotes") or () if url),
            noted.get("head_commit"),
        )
    for harness in _AGENT_HOSTS.values():
        for session, meta in _agent_host_sessions(harness):
            seen.add((harness, session.name))
            yield from map(Held, (meta.get("workspacePaths") or ())[:1])

    places: list[str] = []

    def note(folder: str | Path) -> bool:
        places.append(str(folder))
        return False

    for find in (_opencode, _antigravity, _topsoil):
        try:
            for _ in find(note):
                pass
        except sqlite3.Error as err:
            ui.warn(f"could not read the OpenCode conversations: {err}")
    yield from map(Held, places)
    for harness, session, folder, _ in _typed():
        if (harness, session) not in seen:
            seen.add((harness, session))
            yield Held(folder)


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
    """Write every conversation. One that cannot be read, or a harness whose store cannot,
    is reported and skipped: ``merge`` keeps what earlier exports had of it."""
    mine = owns(source)
    readers: dict[str, Callable[[Mine], Iterator[Found]]] = {
        "claude": partial(_claude, _claude_folders(source)),
        "grok": lambda mine: chain(_grok(mine), _agent_host("grok", mine)),
        "grok-desktop": partial(_agent_host, "grok-desktop"),
        "opencode": _opencode,
        "antigravity": _antigravity,
        "topsoil": _topsoil,
    }
    known = {p.name for p in (source.corpus / "talks").glob("*")}
    for harness, find in readers.items():
        try:
            for session, read in find(mine):
                try:
                    talk = read()
                except _UNREADABLE as err:
                    ui.warn(f"could not read the {harness} conversation {session}: {err}")
                    continue
                if talk:
                    known.add(_folder(harness, session))
                    _write(talk, out)
        except (sqlite3.Error, KeyError) as err:
            ui.warn(f"could not read the {harness} conversations: {err}")
    for talk in _typed_prompts(mine):
        if _folder(talk.harness, talk.session) not in known:
            _write(talk, out)
    folders = {
        folder.name
        for folder in _claude_folders(source)
        if any((out.root / "talks" / f"claude-{f.stem}").exists() for f in folder.glob("*.jsonl"))
    }
    _notes(source, folders, out)
