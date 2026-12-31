"""AI_TOOL / AI_TOOL_RESUME in ~/.localrc: the harness tav, wtc and wta launch."""

from __future__ import annotations

import os
from pathlib import Path

from dotcli.ai import harness
from dotcli.ai.target import Target
from dotcli.core import fs, localrc, paths, proc, ui
from dotcli.core.errors import USAGE, DotError
from dotcli.engine import profiles
from dotcli.engine.model import HARNESSES

_NAMES = "cca|gra|oca|aga|toa"


def current() -> tuple[str, str]:
    """AI_TOOL and AI_TOOL_RESUME. ~/.localrc wins over the environment, so switching with
    ``dot ai tool`` takes effect at once in open shells and panes."""
    file = paths.localrc()
    found = (
        localrc.assigned("AI_TOOL", file) or os.environ.get("AI_TOOL"),
        localrc.assigned("AI_TOOL_RESUME", file) or os.environ.get("AI_TOOL_RESUME"),
    )
    if not (found[0] and found[1]):
        raise DotError("AI_TOOL / AI_TOOL_RESUME unset; run dot ai tool")
    return found[0], found[1]


def current_for(folder: Path | None = None) -> tuple[str, str]:
    """``current()``, or the project's harness when that project has one this machine allows."""
    pair = current()
    from dotcli.projects import harness as project_harness
    from dotcli.projects.project import Project

    try:
        project = Project.detect(folder)
    except DotError:
        return pair
    name = project_harness.read(project)
    if name is None:
        return pair
    profile = profiles.active(paths.dotfiles_dir())
    if not harness.allowed(name, profile):
        ui.warn(
            f"{name} is this project's harness but is not enabled on this machine; using AI_TOOL"
        )
        return pair
    return harness.cli(name)


def set_tool(target: Target, name: str) -> None:
    """Write ``name``'s alias and resume command, and update tmux's global environment
    so new panes see it."""
    alias, resume = harness.cli(name)
    file = target.home / ".localrc"
    localrc.write_ai_tool(
        alias,
        resume,
        path=file,
        backup=lambda p: fs.backup(
            p, root=target.root, home=target.home, backup_dir=target.backup_dir
        ),
    )
    if target.live and proc.which("tmux") and proc.ok(["tmux", "info"]):
        proc.ok(["tmux", "set-environment", "-g", "AI_TOOL", alias])
        proc.ok(["tmux", "set-environment", "-g", "AI_TOOL_RESUME", resume])
    target.changes.note(f"AI_TOOL={alias} in ~/.localrc")
    ui.info(f'Set AI_TOOL={alias}, AI_TOOL_RESUME="{resume}" in ~/.localrc')
    ui.info("Reload current shell: source ~/.localrc  (or open a new shell)")


def _pick(target: Target) -> str | None:
    """Offer the enabled harnesses, the profile's default first."""
    default = target.profile.ai_default if target.profile else None
    order = [default] if default in target.harnesses else []
    order += [h for h in target.harnesses if h != default]
    if not order:
        ui.warn("No AI harness is enabled on this machine")
        return None
    choice = ui.pick(
        "Select your preferred AI CLI (used by tav, wtc, wta):",
        [harness.label(h) for h in order],
    )
    return None if choice is None else order[choice]


def choose(target: Target, name: str | None) -> None:
    """Set the AI tool to ``name`` (cca, gra, oca, aga or a harness name), or pick one.

    Only harnesses the profile allows are accepted or offered.
    """
    if name:
        chosen = harness.normalize(name)
        if chosen is None:
            raise DotError(f"Unknown AI tool: {name} (choose: cca, gra, oca, aga, toa)", USAGE)
        if not harness.allowed(chosen, target.profile):
            profile = target.profile.name if target.profile else ""
            raise DotError(f"{chosen} is not in profiles/{profile}.yaml")
    else:
        current = localrc.ai_tool(target.home / ".localrc")
        if current is not None:
            ui.info(f"AI tool already set in ~/.localrc: {current}")
            if not ui.interactive() or not ui.confirm("Reconfigure?"):
                return
        if not ui.interactive():
            ui.warn(f"No picker here — pass the tool name directly: dot ai tool {{{_NAMES}}}")
            return
        chosen = _pick(target)
        if chosen is None:
            ui.info("No selection — leaving AI_TOOL unchanged")
            return
    set_tool(target, chosen)


def apply_default(target: Target, *, picker: bool = False) -> None:
    """Write the profile's ``ai.default`` when ~/.localrc has no AI_TOOL yet. With
    ``picker``, fall back to the picker when the profile has none."""
    if localrc.ai_tool(target.home / ".localrc") is not None:
        return
    default = target.profile.ai_default if target.profile else None
    if default:
        if default in HARNESSES and target.profile and default in target.profile.items:
            if not harness.installed(default, target.home):
                ui.warn(f"{default} is the profile default but is not installed yet")
            choose(target, default)
            return
        ui.warn(f"Profile ai.default '{default}' is not one of its harness items — ignoring")
    if picker:
        choose(target, None)
