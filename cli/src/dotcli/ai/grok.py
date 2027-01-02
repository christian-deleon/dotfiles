"""Grok Build: ~/.grok links, the live config.toml, folder trust, bash completion, and
~/.cursor sync when the Grok Build desktop app is present."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any, cast

from dotcli.ai import agents, env, grok_toml, links
from dotcli.ai.target import Target
from dotcli.core import fs, jsonfile, proc, ui

type Json = dict[str, Any]

_FOLDER = re.compile(r'^\[folders\."([^"]+)"\]$')
DESKTOP_RULE_MARK = "# Rendered by the dotfiles installer from ai/rules/"
_DESKTOP_HOOKS: tuple[tuple[str, tuple[tuple[str, int, int | None], ...]], ...] = (
    ("sessionStart", (("session_start_layout.sh", 15, None),)),
    ("preToolUse", (("pre_tool_use_boundaries.sh", 10, None),)),
    ("stop", (("stop_notify.sh", 10, None), ("issue_close_gate.sh", 30, 1))),
)


def _source(target: Target) -> Path:
    return target.root / "grok" / ".grok"


def _read(path: Path) -> tuple[bytes, str]:
    """The file's bytes and its text with universal newlines (empty when missing)."""
    raw = path.read_bytes() if path.exists() else b""
    return raw, raw.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")


def write_config(path: Path, raw: bytes, text: str) -> bool:
    """Replace the file (or the file a link there points to) with ``text``, mode 0600,
    unless it already holds it. True when it was written."""
    real = Path(os.path.realpath(path))
    new = text.encode("utf-8")
    if real.exists() and raw == new:
        real.chmod(0o600)
        return False
    real.parent.mkdir(parents=True, exist_ok=True)
    fs.atomic_write(real, new, mode=0o600)
    return True


def config_path(target: Target) -> Path:
    return target.home / ".grok" / "config.toml"


def ensure_config(target: Target) -> None:
    """Seed the live config.toml if missing (never a link: Grok mutates it), then force
    the compat and folder-trust tables and upsert base.toml and the profile's overlay."""
    src = _source(target)
    dest = config_path(target)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists() and (src / "config.toml").is_file():
        shutil.copyfile(src / "config.toml", dest)
        dest.chmod(0o600)
        ui.info("Seeded ~/.grok/config.toml from repo")
        target.changes.note("seeded ~/.grok/config.toml")

    overlays = [src / "base.toml"] if (src / "base.toml").is_file() else []
    if target.profile and (src / "overlays" / f"{target.profile.name}.toml").is_file():
        overlays.append(src / "overlays" / f"{target.profile.name}.toml")
    try:
        raw, text = _read(dest)
        text = grok_toml.merge_config(text)
        for i, overlay in enumerate(overlays):
            if i:
                text = grok_toml.merge_config(text)
            text = grok_toml.overlay_config(text, overlay.read_text(), str(overlay))
        if write_config(dest, raw, text):
            target.changes.note("updated ~/.grok/config.toml")
    except OSError, UnicodeDecodeError:
        ui.warn("Could not merge the Grok base config and profile overlay")


def ensure_trusted_folders(target: Target) -> None:
    """Add the baseline grants in grok/.grok/trusted_folders.toml to the live store.

    Never a link: Grok rewrites that file when you approve or revoke a path. ``$HOME``
    and a leading ``~`` in the managed keys are expanded for this home.
    """
    managed = _source(target) / "trusted_folders.toml"
    if not managed.is_file():
        return
    dest = target.home / ".grok" / "trusted_folders.toml"
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        dest.touch()
        dest.chmod(0o600)

    home = str(target.home)
    wanted: list[str] = []
    for line in managed.read_text().splitlines():
        if match := _FOLDER.match(line):
            path = match.group(1).replace("$HOME", home)
            wanted.append(home + path[1:] if path.startswith("~") else path)

    content = dest.read_text()
    added = 0
    for path in wanted:
        header = f'[folders."{path}"]'
        if header in content:
            continue
        text = ""
        if content:
            text = "\n\n" if not content.endswith("\n") else "\n"
        text += f"{header}\ntrusted = true\ndecided_at = {int(time.time())}\n"
        with dest.open("a") as handle:
            handle.write(text)
        content += text
        added += 1
        ui.info(f"Trusted Grok folder: {path}")
    dest.chmod(0o600)
    if added:
        target.changes.note(f"trusted {added} Grok folders")
        ui.info(f"Merged {added} Grok folder trust grant(s) into trusted_folders.toml")


def ensure_completion(target: Target) -> None:
    """Cache ``grok completions bash`` where bash-completion loads it on the first Tab:
    sourcing its ~360 KB in every new shell is too slow."""
    if not proc.which("grok"):
        return
    dest = target.xdg("XDG_DATA_HOME", ".local/share") / "bash-completion/completions/grok"
    dest.parent.mkdir(parents=True, exist_ok=True)
    result = subprocess.run(["grok", "completions", "bash"], capture_output=True, check=False)
    if result.returncode != 0 or not result.stdout:
        ui.warn("Could not generate grok bash completion")
        return
    if dest.is_file() and dest.read_bytes() == result.stdout:
        return
    fs.atomic_write(dest, result.stdout, mode=0o644)
    target.changes.note("updated grok bash completion")


def _second_line(path: Path) -> str:
    lines = path.read_text(encoding="utf-8", errors="replace").split("\n", 2)
    return lines[1] if len(lines) > 1 else ""


def render_desktop_rules(target: Target, src: Path, dest: Path) -> None:
    """Render ``ai/rules/**/*.md`` as ``alwaysApply: true`` ``.mdc`` files in ``dest``.

    Grok Build desktop runs Cursor's agent host, whose ``~/.grok/rules/`` reader sits
    behind a remote feature gate and which does not read ``~/.claude/rules/``. It walks
    ancestor ``.cursor/rules/*.mdc`` directories up through ``~/.cursor/rules/``, and
    deduplicates identical rule bodies if ``~/.grok/rules/`` reading is later switched on.
    """
    if not src.is_dir():
        return
    dest.mkdir(parents=True, exist_ok=True)
    keep: set[str] = set()
    rendered = 0
    for file in links.markdown_files(src):
        out_name = f"{file.stem}.mdc"
        if out_name in keep:
            ui.warn(f"Rule name collision, skipping: {file}")
            continue
        keep.add(out_name)
        body = file.read_text(encoding="utf-8", errors="replace").strip()
        want = (
            f"---\n"
            f"{DESKTOP_RULE_MARK}{file.relative_to(src)}; "
            f"edit that file, then run dot self update.\n"
            f"alwaysApply: true\n"
            f"---\n\n"
            f"{body}\n"
        )
        out = dest / out_name
        if out.exists() or out.is_symlink():
            if out.is_symlink() or not _second_line(out).startswith(DESKTOP_RULE_MARK):
                ui.warn(f"Path already exists, skipping: {out}")
                continue
            if out.read_text(encoding="utf-8", errors="replace") == want:
                continue
        try:
            fs.atomic_write(out, want, mode=0o644)
        except OSError:
            ui.warn(f"Could not render {out}")
            continue
        rendered += 1

    for file in links.visible(dest):
        if file.suffix != ".mdc" or file.is_symlink() or not file.is_file() or file.name in keep:
            continue
        if _second_line(file).startswith(DESKTOP_RULE_MARK):
            file.unlink()
            target.changes.note(f"removed {target.tilde(file)}")
    if rendered:
        target.changes.note(f"rendered {rendered} rules in {target.tilde(dest)}")


def ensure_desktop_hooks(target: Target) -> None:
    """Merge ``ai/hooks`` entries into ``~/.cursor/hooks.json``, keeping foreign hooks.

    Command paths match ``~/.claude/settings.json`` so Cursor's hook loader deduplicates
    them on machines that also have Claude Code, while still delivering them on machines
    without Claude or with third-party hook imports disabled.
    """
    dest = target.home / ".cursor" / "hooks.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        current = jsonfile.load_object(dest, empty={}) or {}
    except ValueError:
        ui.warn(
            "Could not parse or merge ~/.cursor/hooks.json — "
            "leaving Grok Build desktop app hooks unchanged"
        )
        return

    hooks_dir = str(target.ai / "hooks")
    ours = f"{hooks_dir}/"
    raw_hooks = current.get("hooks")
    existing: Json = cast(Json, raw_hooks) if isinstance(raw_hooks, dict) else {}
    events: Json = {}
    for step, items in existing.items():
        if not isinstance(items, list):
            continue
        kept = [
            item
            for item in cast(list[Json], items)
            if not str(item.get("command") or "").startswith(ours)
        ]
        if kept:
            events[step] = kept

    for step, scripts in _DESKTOP_HOOKS:
        entries: list[Json] = list(cast(list[Json], events.get(step, [])))
        for script, timeout, loop_limit in scripts:
            entry: Json = {
                "type": "command",
                "command": f"{hooks_dir}/{script}",
                "timeout": timeout,
            }
            if loop_limit is not None:
                entry["loop_limit"] = loop_limit
            entries.append(entry)
        events[step] = entries

    version = current.get("version", 1)
    rest = {k: v for k, v in current.items() if k not in ("version", "hooks")}
    merged: Json = {"version": version, **rest, "hooks": events}
    if merged == current:
        return
    fs.atomic_write(dest, jsonfile.pretty(merged), mode=0o644)
    target.changes.note("updated Grok Build desktop app hooks in ~/.cursor/hooks.json")


def install_desktop(target: Target) -> None:
    """Sync skills, subagents, rules, hooks and any linked env into ``~/.cursor`` when the
    Grok Build desktop app has created that directory."""
    cursor = target.home / ".cursor"
    if not cursor.is_dir():
        return
    links.link_entries(target, target.ai / "skills", cursor / "skills")
    agents.install(target, "grok-desktop", cursor / "agents")
    render_desktop_rules(target, target.ai / "rules", cursor / "rules")
    ensure_desktop_hooks(target)
    env.sync_cursor(target)


def install(target: Target) -> None:
    ui.info("Installing Grok Build config from ai/...")
    home = target.home / ".grok"
    links.link_entries(target, target.ai / "skills", home / "skills")
    agents.install(target, "grok", home / "agents")
    links.link_entries(target, target.ai / "hooks", home / "hooks")
    links.link_rules_flat(target, target.ai / "rules", home / "rules")
    for name in ("pager.toml", "keybindings.toml"):
        src = _source(target) / name
        if src.is_file():
            fs.link_file(
                src,
                home / name,
                root=target.root,
                home=target.home,
                backup_dir=target.backup_dir,
                changes=target.changes,
            )
    ensure_config(target)
    ensure_trusted_folders(target)
    ensure_completion(target)
    install_desktop(target)
    ui.info("Installed Grok Build config")
