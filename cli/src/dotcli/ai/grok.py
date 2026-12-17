"""Grok Build: ~/.grok links, the live config.toml, folder trust and bash completion."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from dotcli.ai import agents, grok_toml, links
from dotcli.ai.target import Target
from dotcli.core import fs, proc, ui

_FOLDER = re.compile(r'^\[folders\."([^"]+)"\]$')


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


def install(target: Target) -> None:
    ui.info("Installing Grok Build config from ai/...")
    home = target.home / ".grok"
    links.link_entries(target, target.ai / "skills", home / "skills")
    agents.install(target, "grok", home / "agents")
    links.link_entries(target, target.ai / "hooks", home / "hooks")
    links.link_rules_flat(target, target.ai / "rules", home / "rules")
    pager = _source(target) / "pager.toml"
    if pager.is_file():
        fs.link_file(
            pager,
            home / "pager.toml",
            root=target.root,
            home=target.home,
            backup_dir=target.backup_dir,
            changes=target.changes,
        )
    ensure_config(target)
    ensure_trusted_folders(target)
    ensure_completion(target)
    ui.info("Installed Grok Build config")
