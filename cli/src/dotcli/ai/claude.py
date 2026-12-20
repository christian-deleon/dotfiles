"""Claude Code: ~/.claude skills, agents, rules and the hooks in settings.json."""

from __future__ import annotations

from typing import Any, cast

from dotcli.ai import agents, links
from dotcli.ai.target import Target
from dotcli.core import fs, jsonfile, ui

type Json = dict[str, Any]

# Notification skips idle_prompt: it repeats the Stop toast ~60s after a turn. PreToolUse
# on AskUserQuestion marks the session blocked so `send` does not type into the question.
# StopFailure replaces Stop when a turn ends on an API error, so it marks the session idle.
_HOOKS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("SessionStart", "", ("session_state.sh idle", "session_start_layout.sh")),
    ("UserPromptSubmit", "", ("user_prompt_submit_clear.sh", "session_state.sh working")),
    ("PreToolUse", "AskUserQuestion", ("session_state.sh blocked",)),
    ("PreToolUse", "", ("pre_tool_use_boundaries.sh",)),
    ("PostToolUse", "", ("session_state.sh working",)),
    ("Stop", "", ("stop_notify.sh", "session_state.sh idle", "issue_close_gate.sh")),
    ("StopFailure", "", ("session_state.sh idle",)),
    (
        "Notification",
        "permission_prompt|elicitation_dialog",
        ("notification_notify.sh", "session_state.sh blocked"),
    ),
    ("SessionEnd", "", ("session_state.sh exited",)),
)

# Empty strings keep Claude out of commit trailers and PR bodies; sessionUrl drops the
# Claude-Session trailer from cloud sessions.
_ATTRIBUTION = {"commit": "", "pr": "", "sessionUrl": False}

# Home credentials. A repo .claude/settings.json would not reach Grok or Antigravity,
# and would not apply on a machine whose session never starts inside this repo.
_SECRET_DENY = (
    "Read(~/.ssh/**)",
    "Read(~/.aws/**)",
    "Read(~/.config/op/**)",
)


def _merge(settings: Json, hooks_dir: str) -> Json:
    """Every hook pointing into ai/hooks is dropped and the wanted set re-added, so a
    renamed or retired script leaves no entry behind; hooks from other tools stay."""
    ours = f"{hooks_dir}/"
    merged = dict(settings)
    events: Json = {}
    for event, groups in cast(Json, settings.get("hooks") or {}).items():
        kept: list[Json] = []
        for group in cast(list[Json], groups):
            entries = [
                h
                for h in cast(list[Json], group["hooks"])
                if not str(h.get("command") or "").startswith(ours)
            ]
            if entries:
                kept.append({**group, "hooks": entries})
        if kept:
            events[event] = kept
    for event, matcher, scripts in _HOOKS:
        group: Json = {
            "hooks": [{"type": "command", "command": f"{hooks_dir}/{s}"} for s in scripts]
        }
        if matcher:
            group["matcher"] = matcher
        events[event] = [*events.get(event, []), group]
    merged["hooks"] = events
    merged["attribution"] = {**cast(Json, settings.get("attribution") or {}), **_ATTRIBUTION}
    _deny_secrets(merged)
    return merged


def _deny_secrets(settings: Json) -> None:
    """Add the home-credential Read rules, keeping every deny the user already set."""
    raw = settings.get("permissions")
    permissions: Json = cast(Json, raw) if isinstance(raw, dict) else {}
    settings["permissions"] = permissions
    found = permissions.get("deny")
    items = cast(list[object], found) if isinstance(found, list) else []
    deny = [str(item) for item in items]
    for rule in _SECRET_DENY:
        if rule not in deny:
            deny.append(rule)
    permissions["deny"] = deny


def ensure_settings(target: Target) -> None:
    """Merge the ai/hooks registrations and blank attribution into the live settings.json.

    The file is never replaced wholesale: Claude stores permissions and model choice there.
    """
    dest = target.home / ".claude" / "settings.json"
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text("{}\n")
    try:
        current = jsonfile.load_object(dest) or {}
        merged = _merge(current, str(target.ai / "hooks"))
    except ValueError, KeyError, TypeError, AttributeError:
        ui.warn(
            "Could not parse or merge ~/.claude/settings.json — leaving Claude settings unchanged"
        )
        return
    if merged == current:
        return
    fs.atomic_write(dest, jsonfile.pretty(merged), mode=0o600)
    target.changes.note("updated Claude hooks in ~/.claude/settings.json")


def install(target: Target) -> None:
    ui.info("Installing Claude Code config from ai/...")
    home = target.home / ".claude"
    home.mkdir(parents=True, exist_ok=True)
    links.link_entries(target, target.ai / "skills", home / "skills")
    agents.install(target, "claude", home / "agents")
    links.link_rules_flat(target, target.ai / "rules", home / "rules")
    ensure_settings(target)
    ui.info("Installed Claude Code config")
