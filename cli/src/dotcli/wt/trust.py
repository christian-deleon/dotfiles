"""Pre-accept each harness's "do you trust this folder?" question, which would block an
unattended agent in a new worktree.

Running sessions rewrite these files often, so a JSON file is replaced only when it is
unchanged since it was read, with a few tries when it changed.
"""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

from dotcli.core import fs

_TRIES = 5
_RETRY = 0.2


def _folder(path: Path) -> str | None:
    """The physical path; None for the home folder or ``/``, which are never trusted."""
    real = os.path.realpath(path)
    return None if real in ("/", os.path.realpath(Path.home())) else real


def grok(path: Path) -> None:
    folder = _folder(path)
    if folder is None:
        return
    dest = Path.home() / ".grok/trusted_folders.toml"
    dest.parent.mkdir(parents=True, exist_ok=True)
    header = f'[folders."{folder}"]'
    text = dest.read_text() if dest.exists() else ""
    if header in text:
        return
    lead = ""
    if text:
        lead = "\n" if text.endswith("\n") else "\n\n"
    with dest.open("a") as handle:
        handle.write(f"{lead}{header}\ntrusted = true\ndecided_at = {int(time.time())}\n")
    dest.chmod(0o600)


def _update_json(
    file: Path, done: Callable[[dict[str, Any]], bool], change: Callable[[dict[str, Any]], None]
) -> None:
    """Apply ``change`` unless ``done``; a missing file starts as ``{}``. Gives up on a
    file that is not a JSON object."""
    for attempt in range(_TRIES):
        if attempt:
            time.sleep(_RETRY)
        before = file.read_bytes() if file.exists() else None
        try:
            data: object = json.loads(before) if before and before.strip() else {}
        except ValueError:
            return
        if not isinstance(data, dict):
            return
        config = cast(dict[str, Any], data)
        if done(config):
            return
        change(config)
        current = file.read_bytes() if file.exists() else None
        if current == before:
            fs.atomic_write(
                file, json.dumps(config, indent=2, ensure_ascii=False) + "\n", mode=0o600
            )
            return


def claude(path: Path) -> None:
    """Only an existing config: a fresh one is Claude's to write on first login."""
    folder = _folder(path)
    config_dir = os.environ.get("CLAUDE_CONFIG_DIR")
    file = Path(config_dir) / ".claude.json" if config_dir else Path.home() / ".claude.json"
    if folder is None or not file.is_file():
        return

    def projects(config: dict[str, Any]) -> dict[str, Any]:
        return cast(dict[str, Any], config.setdefault("projects", {}))

    def done(config: dict[str, Any]) -> bool:
        listed = cast(dict[str, Any], config.get("projects") or {})
        entry = cast(dict[str, Any], listed.get(folder) or {})
        return entry.get("hasTrustDialogAccepted") is True

    def change(config: dict[str, Any]) -> None:
        projects(config).setdefault(folder, {})["hasTrustDialogAccepted"] = True

    _update_json(file, done, change)


def antigravity(path: Path) -> None:
    """Seeds settings.json when it is missing: OAuth lives in the keyring, so a fresh
    login may not have written it."""
    folder = _folder(path)
    if folder is None:
        return
    file = Path.home() / ".gemini/antigravity-cli/settings.json"
    file.parent.mkdir(parents=True, exist_ok=True)

    def done(config: dict[str, Any]) -> bool:
        return folder in (config.get("trustedWorkspaces") or [])

    def change(config: dict[str, Any]) -> None:
        config["trustedWorkspaces"] = [*(config.get("trustedWorkspaces") or []), folder]

    _update_json(file, done, change)


def all_harnesses(path: Path) -> None:
    grok(path)
    claude(path)
    antigravity(path)
