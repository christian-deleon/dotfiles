"""Antigravity CLI (agy): ~/.gemini/config, which the Antigravity App and IDE share.

Omarchy links its own skills into skills/ there; those links point outside ai/, so the
link sync leaves them alone.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from dotcli.ai import agents, links
from dotcli.ai.target import Target
from dotcli.core import fs, jsonfile, ui

RULE_MARK = "# Rendered by the dotfiles installer from ai/rules/"


def _third_line(path: Path) -> str:
    lines = path.read_text(errors="replace").split("\n", 3)
    return lines[2] if len(lines) > 2 else ""


def render_rules(target: Target, src: Path, dest: Path) -> None:
    """A ``trigger: always_on`` stub per rule that includes the canonical file.

    Antigravity loads a rule only when its frontmatter names a trigger, and ai/rules/
    files have none. Each stub inlines its source with ``@[label](path)``, so edits to
    ai/rules/ take effect without an update. Basenames are flattened like the other
    harnesses'; a stub is rewritten only when it changes.
    """
    if not src.is_dir():
        return
    dest.mkdir(parents=True, exist_ok=True)
    keep: set[str] = set()
    rendered = 0
    for file in links.markdown_files(src):
        if file.name in keep:
            ui.warn(f"Rule name collision, skipping: {file}")
            continue
        keep.add(file.name)
        include = target.tilde(file)
        want = (
            f"---\ntrigger: always_on\n{RULE_MARK}{file.relative_to(src)}; edit that file "
            f"directly.\n---\n@[{file.stem}]({include})\n"
        )
        out = dest / file.name
        if out.exists():
            if out.is_symlink() or not _third_line(out).startswith(RULE_MARK):
                ui.warn(f"Path already exists, skipping: {out}")
                continue
            if out.read_text(errors="replace") == want:
                continue
        try:
            fs.atomic_write(out, want)
        except OSError:
            ui.warn(f"Could not render {out}")
            continue
        rendered += 1

    for file in links.visible(dest):
        if file.suffix != ".md" or file.is_symlink() or not file.is_file() or file.name in keep:
            continue
        if _third_line(file).startswith(RULE_MARK):
            file.unlink()
            target.changes.note(f"removed {target.tilde(file)}")
    if rendered:
        target.changes.note(f"rendered {rendered} rules in {target.tilde(dest)}")


def _merge_json(
    target: Target, dest: Path, label: str, what: str, mode: int, data: dict[str, Any]
) -> None:
    """Set ``data``'s keys in the JSON object at ``dest`` (blank or missing: ``{}``)."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        current = jsonfile.load_object(dest, empty={}) or {}
    except ValueError:
        ui.warn(f"Could not parse or merge {label} — leaving Antigravity {what} unchanged")
        return
    merged = {**current, **data}
    if merged == current:
        return
    fs.atomic_write(dest, jsonfile.pretty(merged), mode=mode)
    target.changes.note(f"updated Antigravity {what} in {label}")


def ensure_hooks(target: Target) -> None:
    """Own the ``dotfiles`` entry of hooks.json; other entries (yours, or toggled in
    /hooks) are kept.

    Antigravity has no prompt-submit, notification or session-end events: PreInvocation
    stands in for prompt submit, a PreToolUse on ask_question marks the session blocked,
    and `dot wt` marks the pane exited when agy quits. PreToolUse handlers must print a
    decision, so that one ends by allowing the call.
    """
    d = str(target.ai / "hooks")
    allow = 'echo \'{"decision":"allow"}\''

    def cmd(command: str, timeout: int) -> dict[str, Any]:
        return {"type": "command", "command": f"{d}/{command}", "timeout": timeout}

    ours = {
        "SessionStart": [cmd("session_state.sh idle", 5)],
        "PreInvocation": [
            cmd("user_prompt_submit_clear.sh", 5),
            cmd("session_state.sh working", 5),
        ],
        "PreToolUse": [
            {
                "matcher": "^ask_question$",
                "hooks": [
                    cmd(f"notification_notify.sh; {d}/session_state.sh blocked; {allow}", 10)
                ],
            },
            {"matcher": "", "hooks": [cmd("pre_tool_use_boundaries.sh", 10)]},
        ],
        "PostToolUse": [{"matcher": "", "hooks": [cmd("session_state.sh working", 5)]}],
        "Stop": [
            cmd("stop_notify.sh", 10),
            cmd("session_state.sh idle", 5),
            cmd("issue_close_gate.sh", 30),
        ],
    }
    dest = target.home / ".gemini/config/hooks.json"
    _merge_json(target, dest, "~/.gemini/config/hooks.json", "hooks", 0o644, {"dotfiles": ours})


def ensure_settings(target: Target) -> None:
    """Non-default CLI preferences; runtime state (model, trustedWorkspaces, permissions)
    is kept. Only non-default values belong here: agy strips keys that match its
    defaults on startup."""
    dest = target.home / ".gemini/antigravity-cli/settings.json"
    _merge_json(
        target,
        dest,
        "~/.gemini/antigravity-cli/settings.json",
        "settings",
        0o600,
        {
            "$schema": "https://antigravity.google/schemas/v1/settings.json",
            "clearScrollbackOnResize": False,
            "pickerGrouping": "grouped",
        },
    )


def install(target: Target) -> None:
    ui.info("Installing Antigravity CLI config from ai/...")
    home = target.home / ".gemini/config"
    home.mkdir(parents=True, exist_ok=True)
    links.link_entries(target, target.ai / "skills", home / "skills")
    agents.install(target, "antigravity", home / "agents")
    render_rules(target, target.ai / "rules", home / "rules")
    ensure_hooks(target)
    ensure_settings(target)
    ui.info("Installed Antigravity CLI config")
