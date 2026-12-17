"""Carry out an install plan, acting only on differences, and apply tombstones.

An install runs in passes over the plan: one batched package-manager call for every
missing package item (retried one by one if the batch fails), then release downloads
(falling back to the item's script), then scripts; then configs in item order (stow
links that are not already right, and handlers); then ``post_install`` hooks of items
that did not fail. Handlers and hooks run once per process.
"""

from __future__ import annotations

import shutil
from collections.abc import Iterable
from pathlib import Path

from dotcli.core import changes, fs, paths, proc, ui
from dotcli.engine import handlers, pkg, release
from dotcli.engine.host import Host
from dotcli.engine.model import (
    Profile,
    Tombstone,
    load_manifest,
    load_tombstones,
    tombstone_name_ok,
)
from dotcli.engine.plan import Method, Presence, Status, Step, build_plan

_omadot_tried = False


def run_script(script: Path) -> bool:
    return proc.run(["bash", script], check=False) == 0


def _install_tools(ready: list[Step], pm: str) -> list[str]:
    """Install what is missing; returns the items that failed."""
    failed: list[str] = []
    batch: list[tuple[str, str]] = []
    releases: list[Step] = []
    scripts: list[tuple[str, Path]] = []
    for step in ready:
        choice = step.install
        if choice is None or step.present:
            continue
        name = step.item.name
        match choice.method:
            case Method.PACKAGE:
                batch.append((name, choice.package or ""))
            case Method.RELEASE:
                releases.append(step)
            case Method.SCRIPT if choice.script is not None:
                scripts.append((name, choice.script))
            case _:
                ui.warn(f"No install method for {name} on this system ({pm})")
                failed.append(name)

    if batch:
        ui.info(f"Installing {' '.join(n for n, _ in batch)} via {pm}...")
        if pkg.install(pm, [p for _, p in batch]):
            for name, _ in batch:
                changes.RECORDER.note(f"installed {name}")
        else:
            ui.warn("Batch install failed — retrying one at a time")
            for name, package in batch:
                if pkg.install(pm, [package]):
                    changes.RECORDER.note(f"installed {name}")
                else:
                    ui.warn(f"Failed to install {name}")
                    failed.append(name)

    for step in releases:
        name, script = step.item.name, step.install.script if step.install else None
        if release.install_item(step.item):
            changes.RECORDER.note(f"installed {name}")
        elif script is not None:
            ui.warn(f"Release install of {name} failed — trying its script")
            scripts.append((name, script))
        else:
            ui.warn(f"Failed to install {name}")
            failed.append(name)

    for name, script in scripts:
        ui.info(f"Installing {name} via script...")
        if run_script(script):
            changes.RECORDER.note(f"installed {name}")
            ui.info(f"Installed {name}")
        else:
            ui.warn(f"Failed to install {name}")
            failed.append(name)
    return failed


def install_stow_config(package: str, *, root: Path, pm: str) -> bool:
    """Link ``package`` into ~/.config: through omadot when stow is here, else a plain
    symlink. Nothing happens when the link is already right."""
    global _omadot_tried
    if not (root / package).is_dir():
        ui.warn(f"Stow package not found: {package}")
        return False
    config = Path.home() / ".config"
    src = root / package / ".config" / package
    if src.is_dir():
        target = config / package
    else:
        matches = sorted((root / package / ".config").glob(f"{package}.*"))
        if not matches:
            ui.warn(f"Package contents not found for {package}")
            return False
        src = matches[0]
        target = config / src.name

    if target.is_symlink() and fs.same_file(target, src):
        return True
    if target.exists() and not target.is_symlink():
        fs.backup(target, root=root, home=Path.home(), backup_dir=paths.backup_dir())
        if target.is_dir():
            shutil.rmtree(target)
        else:
            target.unlink()
    if target.is_symlink() and not target.exists():
        target.unlink()

    pkg.ensure_stow(pm)
    if not _omadot_tried:
        _omadot_tried = True
        pkg.ensure_omadot()
    config.mkdir(parents=True, exist_ok=True)
    if proc.which("stow") and proc.which("omadot"):
        if proc.run(["omadot", "put", package], check=False) != 0:
            ui.warn(f"Failed to stow {package}")
            return False
    else:
        try:
            target.symlink_to(src)
        except OSError:
            ui.warn(f"Failed to link {package}")
            return False
    changes.RECORDER.note(f"stowed {package}")
    ui.info(f"Stowed {package}")
    return True


def _configure(step: Step, *, root: Path, pm: str, bash: set[str]) -> bool:
    config = step.item.config
    if config is None:
        return True
    if config.type == "stow":
        return install_stow_config(step.item.config_package, root=root, pm=pm)
    name = config.handler or ""
    if not handlers.defined(name, bash):
        ui.warn(f"Handler function not defined: {name} (referenced by {step.item.name})")
        return False
    return handlers.run_once(name, root=root)


def _hooks(steps: Iterable[Step], failed: set[str], bash: set[str], root: Path) -> None:
    for step in steps:
        if step.item.name in failed:
            continue
        for hook in step.item.post_install:
            if handlers.ran(hook):
                continue
            if not handlers.defined(hook, bash):
                ui.warn(f"Post-install hook not defined: {hook} (referenced by {step.item.name})")
                continue
            ui.info(f"Post-install: {hook}")
            if not handlers.run_once(hook, root=root):
                ui.warn(f"Post-install hook failed: {hook}")


def install_items(
    names: Iterable[str],
    *,
    root: Path,
    host: Host,
    profile: Profile | None,
    tools_only: bool = False,
    present: Presence | None = None,
) -> bool:
    """Install manifest items by name (aliases allowed): binaries, configs, then hooks.
    One item failing does not stop the rest; False when any failed, was unknown, or was
    refused."""
    pkg.path_prepend(paths.bin_dir())
    manifest = load_manifest(root / "manifest.yaml")
    result = build_plan(manifest, names, host=host, root=root, profile=profile, present=present)
    ok = True
    for name in result.unknown:
        ui.warn(f"Unknown item: {name}")
        ok = False
    ready: list[Step] = []
    for step in result.steps:
        if step.status == Status.SKIPPED:
            ui.warn(f"Skipping {step.item.name} — requires not met on this host")
        elif step.status == Status.REFUSED:
            profile_name = profile.name if profile else ""
            ui.warn(
                f"{step.item.name} is not in profiles/{profile_name}.yaml — "
                "add it there to install it"
            )
            ok = False
        else:
            ready.append(step)

    failed = _install_tools(ready, host.pkg_manager)
    if not tools_only:
        bash = handlers.bash_functions(root)
        for step in ready:
            if not _configure(step, root=root, pm=host.pkg_manager, bash=bash):
                failed.append(step.item.name)
        _hooks(ready, set(failed), bash, root)

    if failed:
        ui.warn(f"Failed: {' '.join(dict.fromkeys(failed))}")
        return False
    return ok


def pending_tombstones(root: Path, host: Host) -> list[tuple[Tombstone, Path]]:
    """Residue of retired tools still present here, in tombstone id order."""
    found: list[tuple[Tombstone, Path]] = []
    for stone in sorted(load_tombstones(root / "tombstones.yaml"), key=lambda s: s.id):
        if not host.requires_met(stone.requires):
            continue
        for kind, name in stone.paths:
            base = paths.named_root(kind)
            if base is None:
                continue
            if not tombstone_name_ok(name):
                ui.warn(f"tombstone '{stone.id}': skipping unsafe path name '{name}'")
                continue
            target = base / name
            if not str(target).startswith(f"{base}/"):
                ui.warn(f"tombstone '{stone.id}': refusing path outside root: {target}")
                continue
            if target.exists() or target.is_symlink():
                found.append((stone, target))
    return found


def apply_tombstones(root: Path, host: Host) -> None:
    """Delete residue of retired tools declared in tombstones.yaml, if still present."""
    pending = pending_tombstones(root, host)
    if not pending:
        return
    ui.info("Applying tombstones...")
    announced: set[str] = set()
    for stone, target in pending:
        if stone.id not in announced:
            ui.info(f"Tombstone {stone.id}: {stone.description}")
            announced.add(stone.id)
        if target.is_dir() and not target.is_symlink():
            shutil.rmtree(target)
        else:
            target.unlink()
        ui.info(f"Removed retired path: {target}")
        changes.RECORDER.note(f"removed retired {target}")
    ui.info("Tombstone cleanup complete")
