"""Turn requested item names into the ordered plan an install would follow on this host."""

from __future__ import annotations

import os
import shutil
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from dotcli.core import paths
from dotcli.engine.host import Host
from dotcli.engine.model import HARNESSES, Item, Manifest, Profile

type Presence = Callable[[Item], bool]


class Method(StrEnum):
    PACKAGE = "package"
    RELEASE = "release"
    SCRIPT = "script"


class Status(StrEnum):
    READY = "ready"
    SKIPPED = "skipped"
    """The host does not meet the item's ``requires``."""
    REFUSED = "refused"
    """An AI harness the active profile does not list."""


@dataclass(frozen=True)
class InstallChoice:
    method: Method | None
    """None: nothing installs this item on this host."""
    package: str | None = None
    script: Path | None = None
    """The script for SCRIPT, and RELEASE's fallback when the download fails."""


@dataclass(frozen=True)
class Step:
    input: str
    item: Item
    status: Status
    install: InstallChoice | None
    """None for a config-only item."""
    present: bool | None
    """Whether the tool is already installed; None when not probed (no install, not ready)."""


@dataclass(frozen=True)
class Hook:
    name: str
    item: str


@dataclass(frozen=True)
class Plan:
    pkg_manager: str
    steps: tuple[Step, ...]
    unknown: tuple[str, ...]
    hooks: tuple[Hook, ...]
    """post_install hooks to run, once each, in item order."""

    @property
    def failed(self) -> bool:
        """An install of this plan exits non-zero even if every install succeeds."""
        return bool(self.unknown) or any(s.status == Status.REFUSED for s in self.steps)


def resolve(manifest: Manifest, name: str) -> str | None:
    """The item key for ``name``: itself, or the first item whose ``install.command`` or
    ``config.package`` is ``name``."""
    if name in manifest.items:
        return name
    for key, item in manifest.items.items():
        if (item.install and item.install.command == name) or (
            item.config and item.config.package == name
        ):
            return key
    return None


def _check_root(root: str) -> Path | None:
    match root:
        case "apps":
            return Path("/Applications")
        case "xdg_config":
            return paths.xdg_config()
        case "xdg_data":
            return paths.xdg_data()
        case "xdg_state":
            return paths.xdg_state()
        case "xdg_cache":
            return paths.xdg_cache()
        case "home":
            return Path.home()
        case _:
            return None


def item_present(item: Item) -> bool:
    """Its command is on PATH (release installs' bin dir included), or its
    ``install.check`` path exists."""
    dirs = [str(paths.bin_dir()), *os.environ.get("PATH", "").split(os.pathsep)]
    search = os.pathsep.join(d for d in dirs if d)
    if shutil.which(item.command, path=search):
        return True
    check = item.install.check if item.install else None
    if not check:
        return False
    root_name, _, rel = check.partition(":")
    root = _check_root(root_name)
    return root is not None and (root / rel).exists()


def script_path(item: Item, root: Path) -> Path | None:
    """The item's install script, when its file is in scripts/tools/."""
    name = item.install.script if item.install else None
    script = root / "scripts" / "tools" / name if name else None
    return script if script is not None and script.is_file() else None


def choose_install(item: Item, pkg_manager: str, root: Path) -> InstallChoice | None:
    """Package for this package manager, else release (with the script as fallback),
    else script. A script counts only when its file is in scripts/tools/."""
    install = item.install
    if install is None:
        return None
    script = script_path(item, root)
    if package := install.packages.get(pkg_manager):
        return InstallChoice(Method.PACKAGE, package=package)
    if install.release is not None:
        return InstallChoice(Method.RELEASE, script=script)
    if script is not None:
        return InstallChoice(Method.SCRIPT, script=script)
    return InstallChoice(None)


def harness_refused(name: str, profile: Profile | None) -> bool:
    return name in HARNESSES and profile is not None and name not in profile.items


def build_plan(
    manifest: Manifest,
    names: Iterable[str],
    *,
    host: Host,
    root: Path,
    profile: Profile | None,
    present: Presence | None = None,
) -> Plan:
    """The plan for ``names`` (aliases allowed), de-duplicated by item, first mention first.

    ``profile`` is the active one, whose items decide which AI harnesses may install.
    """
    probe = present or item_present
    steps: list[Step] = []
    unknown: list[str] = []
    seen: set[str] = set()
    for name in names:
        key = resolve(manifest, name)
        if key is None:
            unknown.append(name)
            continue
        if key in seen:
            continue
        seen.add(key)
        item = manifest.items[key]
        if not host.requires_met(item.requires):
            status = Status.SKIPPED
        elif harness_refused(key, profile):
            status = Status.REFUSED
        else:
            status = Status.READY
        install = choose_install(item, host.pkg_manager, root)
        probed = probe(item) if install is not None and status == Status.READY else None
        steps.append(Step(name, item, status, install, probed))

    ready = [s.item for s in steps if s.status == Status.READY]
    # Handlers run before hooks and each runs once, so a hook that is also a handler
    # has already run.
    done = {i.config.handler for i in ready if i.config and i.config.handler}
    hooks: list[Hook] = []
    for item in ready:
        for hook in item.post_install:
            if hook not in done:
                done.add(hook)
                hooks.append(Hook(hook, item.name))
    return Plan(host.pkg_manager, tuple(steps), tuple(unknown), tuple(hooks))
