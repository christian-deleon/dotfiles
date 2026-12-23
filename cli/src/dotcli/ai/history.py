"""Where each harness keeps its past conversations for a folder, and which one to resume.

A worktree window continues the folder's conversation when there is one, and a new
worktree never takes a folder name a past conversation used.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, cast
from urllib.parse import quote

from dotcli.core import proc

_NON_ALNUM = re.compile(r"[^a-zA-Z0-9]")
_PLACEHOLDER_TITLE = "New session - "
_SUBAGENT_KINDS = ("subagent", "subagent_resume")


def _real(path: Path) -> str:
    return os.path.realpath(path)


def claude_home() -> Path:
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")


def claude_folder_name(path: str) -> str:
    """What Claude calls a folder's transcripts: its path with non-alphanumerics as ``-``,
    so several paths can share a name."""
    return _NON_ALNUM.sub("-", path)


def claude_project_dir(path: Path) -> Path:
    return claude_home() / "projects" / claude_folder_name(_real(path))


def antigravity_conversations() -> dict[str, Any]:
    """Antigravity's map of workspace path to its last conversation."""
    cache = Path.home() / ".gemini/antigravity-cli/cache/last_conversations.json"
    try:
        data: object = json.loads(cache.read_text())
    except OSError, ValueError:
        return {}
    return cast(dict[str, Any], data) if isinstance(data, dict) else {}


def grok_home() -> Path:
    return Path(os.environ.get("GROK_HOME") or Path.home() / ".grok")


def grok_sessions() -> Path:
    """One folder per working folder, named by its percent-encoded path."""
    return grok_home() / "sessions"


def grok_sessions_dir(path: Path) -> Path:
    return grok_sessions() / quote(str(path), safe="")


def grok_resume_id(path: Path) -> str | None:
    """The most recently active parent session with a title or real messages. ``grok -c``
    continues the newest session, empty ones included, which shadows the last real one."""
    folder = grok_sessions_dir(path)
    best: tuple[str, str] | None = None
    for file in sorted(folder.glob("*/summary.json")):
        try:
            data: object = json.loads(file.read_text())
        except OSError, ValueError:
            continue
        if not isinstance(data, dict):
            continue
        info = cast(dict[str, Any], data)
        if (info.get("session_kind") or "") in _SUBAGENT_KINDS:
            continue
        if not (info.get("generated_title") or (info.get("num_chat_messages") or 0) > 2):
            continue
        when = str(info.get("last_active_at") or info.get("updated_at") or "")
        session = cast(dict[str, Any], info.get("info") or {}).get("id")
        if session and (best is None or when >= best[0]):
            best = (when, str(session))
    return best[1] if best else None


def _opencode_sessions(*params: str, limit: int) -> list[dict[str, Any]]:
    """Root, unarchived OpenCode sessions with real activity, newest first: tokens spent,
    or a title other than an untouched ``New session - …`` placeholder."""
    if proc.which("opencode") is None:
        return []
    args = ["opencode", "api", "session.list", *params]
    args += ["--param", "parentID=null", "--param", "archived=false", "--param", "order=desc"]
    args += ["--param", f"limit={limit}"]
    try:
        done = proc.capture(args, check=False)
        data: object = json.loads(done.stdout) if done.returncode == 0 else {}
    except OSError, ValueError:
        return []
    listed = cast(dict[str, Any], data).get("data") if isinstance(data, dict) else None
    out: list[dict[str, Any]] = []
    for item in cast(list[Any], listed or []):
        if not isinstance(item, dict):
            continue
        session = cast(dict[str, Any], item)
        tokens = cast(dict[str, Any], session.get("tokens") or {})
        title = session.get("title") or ""
        if (tokens.get("input") or 0) + (tokens.get("output") or 0) > 0 or (
            title and not title.startswith(_PLACEHOLDER_TITLE)
        ):
            out.append(session)
    return out


def opencode_resume_id(path: Path) -> str | None:
    """The newest active root session in exactly this folder."""
    found = _opencode_sessions("--param", f"directory={_real(path)}", limit=20)
    return str(found[0]["id"]) if found and found[0].get("id") else None


def opencode_dirs() -> set[str]:
    """Every folder with an active root session, from one listing of the newest ones."""
    return {str(s["directory"]) for s in _opencode_sessions(limit=500) if s.get("directory")}


def has_history(harness: str, path: Path) -> bool:
    """Whether ``harness`` has a conversation to continue in the folder."""
    match harness:
        case "claude":
            return any(claude_project_dir(path).glob("*.jsonl"))
        case "antigravity":
            return bool(antigravity_conversations().get(_real(path)))
        case "grok":
            return grok_resume_id(path) is not None
        case "opencode":
            return opencode_resume_id(path) is not None
        case _:
            return False
