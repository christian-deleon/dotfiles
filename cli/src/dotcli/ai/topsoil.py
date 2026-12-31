"""Topsoil: ~/.topsoil skills, instructions, hooks and attribution.

Skills are real directories of file links. Always-on rules have no user
rules folder, so TOPSOIL.md includes them. User agents are not loaded yet,
so ai/agents is left alone.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, cast

from dotcli.ai import links
from dotcli.ai.target import Target
from dotcli.core import fs, jsonfile, ui

type Json = dict[str, Any]

RULE_MARK = "<!-- Rendered by the dotfiles installer from ai/rules/"

_HOOKS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("SessionStart", "", ("session_state.sh idle", "session_start_layout.sh")),
    ("UserPromptSubmit", "", ("user_prompt_submit_clear.sh", "session_state.sh working")),
    ("PreToolUse", "ask_user", ("notification_notify.sh", "session_state.sh blocked")),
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

_SECRET_DENY = (
    "Read(~/.ssh/**)",
    "Read(~/.aws/**)",
    "Read(~/.config/op/**)",
)

_ATTRIBUTION = {"commit": "", "pr": ""}


def _managed(path: Path) -> bool:
    if path.is_symlink() or not path.is_file():
        return False
    first = path.read_text(encoding="utf-8", errors="replace").split("\n", 1)[0]
    return first.startswith(RULE_MARK)


def render_instructions(target: Target) -> None:
    """Write ~/.topsoil/TOPSOIL.md as includes of ai/rules and the env AGENTS.md.

    The marker has no ``@``: Topsoil treats ``@path`` in ordinary text as an include.
    A missing include is skipped by Topsoil, so the env line can land before a link.
    """
    dest = target.home / ".topsoil" / "TOPSOIL.md"
    src = target.ai / "rules"
    lines = [RULE_MARK]
    seen: set[str] = set()
    if src.is_dir():
        for file in links.markdown_files(src):
            if file.name in seen:
                ui.warn(f"Rule name collision, skipping: {file}")
                continue
            seen.add(file.name)
            lines.append(f"@{target.tilde(file)}")
    lines.append("@~/.topsoil/AGENTS.md")
    want = "\n".join(lines) + "\n"
    if dest.exists() or dest.is_symlink():
        if dest.is_symlink() or not _managed(dest):
            ui.warn(f"Path already exists, skipping: {dest}")
            return
        if dest.read_text(encoding="utf-8", errors="replace") == want:
            return
    dest.parent.mkdir(parents=True, exist_ok=True)
    fs.atomic_write(dest, want, mode=0o644)
    target.changes.note(f"rendered {target.tilde(dest)}")


def _merge_hooks(settings: Json, hooks_dir: str) -> Json:
    """Drop hooks that point into ai/hooks and re-add the wanted set."""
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
    _deny_secrets(merged)
    return merged


def _deny_secrets(settings: Json) -> None:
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
    """Merge managed hooks and credential denies into ~/.topsoil/settings.json."""
    dest = target.home / ".topsoil" / "settings.json"
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text("{}\n")
    try:
        current = jsonfile.load_object(dest) or {}
        merged = _merge_hooks(current, str(target.ai / "hooks"))
    except ValueError, KeyError, TypeError, AttributeError:
        ui.warn(
            "Could not parse or merge ~/.topsoil/settings.json — leaving Topsoil settings unchanged"
        )
        return
    if merged == current:
        dest.chmod(0o600)
        return
    fs.atomic_write(dest, jsonfile.pretty(merged), mode=0o600)
    target.changes.note("updated Topsoil hooks in ~/.topsoil/settings.json")


def ensure_config(target: Target) -> None:
    """Blank commit and PR attribution. Region, profile and model stay as they are."""
    dest = target.home / ".topsoil" / "config.json"
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text("{}\n")
    try:
        current = jsonfile.load_object(dest) or {}
    except ValueError:
        ui.warn("Could not parse ~/.topsoil/config.json — leaving Topsoil config unchanged")
        return
    merged = dict(current)
    attribution = current.get("attribution")
    base = cast(Json, attribution) if isinstance(attribution, dict) else {}
    merged["attribution"] = {**base, **_ATTRIBUTION}
    if merged == current:
        dest.chmod(0o600)
        return
    fs.atomic_write(dest, jsonfile.pretty(merged), mode=0o600)
    target.changes.note("updated Topsoil attribution in ~/.topsoil/config.json")


def install(target: Target) -> None:
    ui.info("Installing Topsoil config from ai/...")
    home = target.home / ".topsoil"
    home.mkdir(parents=True, exist_ok=True)
    links.sync_skill_tree(target, target.ai / "skills", home / "skills")
    render_instructions(target)
    ensure_settings(target)
    ensure_config(target)
    ui.info("Installed Topsoil config")
