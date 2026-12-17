"""``dot self check``: the YAML schemas and the references between the files."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import cast

from dotcli.engine import handlers, profiles
from dotcli.engine.model import (
    HARNESSES,
    PKG_MANAGERS,
    Item,
    Manifest,
    Profile,
    display,
    load_manifest,
    load_models,
    load_profile,
    load_tombstones,
    tombstone_name_ok,
)
from dotcli.engine.plan import resolve, script_path


@dataclass
class Findings:
    errors: list[str] = field(default_factory=list[str])
    warnings: list[str] = field(default_factory=list[str])


# Package managers a profile's predicate implies, for the install-method warning.
_PREDICATE_PMS = {
    "darwin": {"brew"},
    "linux": {"arch", "apt", "dnf"},
    "omarchy": {"arch"},
    "amazonlinux": {"dnf"},
    "wsl": {"apt"},
    "sandbox": {"apt"},
}
_LINUX_PREDICATES = {"linux", "wsl", "amazonlinux", "omarchy", "hyprland", "sandbox"}


def _oses(requires: tuple[str, ...]) -> set[str]:
    oses = {"linux", "darwin"}
    if "darwin" in requires:
        oses &= {"darwin"}
    if _LINUX_PREDICATES.intersection(requires):
        oses &= {"linux"}
    return oses


def _pkg_managers(requires: tuple[str, ...]) -> set[str]:
    pms: set[str] = set(PKG_MANAGERS)
    for pred in requires:
        pms &= _PREDICATE_PMS.get(pred, pms)
    oses = _oses(requires)
    if "darwin" not in oses:
        pms.discard("brew")
    if "linux" not in oses:
        pms &= {"brew"}
    return pms


def _installable(item: Item, pms: set[str], oses: set[str], root: Path) -> bool:
    install = item.install
    if install is None:
        return True
    if pms.intersection(install.packages):
        return True
    if install.release is not None and oses & (set(install.release.os) or {"linux"}):
        return True
    return script_path(item, root) is not None


def _roster(root: Path, errors: list[str]) -> set[str] | None:
    file = root / "ai" / "mcp-servers.json.tpl"
    try:
        data: object = json.loads(file.read_text())
    except (OSError, ValueError) as err:
        errors.append(f"{display(file)}: {err}")
        return None
    if not isinstance(data, dict):
        errors.append(f"{display(file)}: expected an object")
        return None
    return set(cast(dict[str, object], data))


def _check_profile(
    file: Path,
    profile: Profile,
    manifest: Manifest,
    roster: set[str] | None,
    root: Path,
    found: Findings,
) -> None:
    src = display(file)
    if not file.name.startswith("_") and profile.name != file.stem:
        found.errors.append(f"{src}: name: {profile.name!r} does not match the file name")
    extras = {extra.name for extra in profiles.CORE_EXTRAS}
    for extra in profile.core_extras:
        if extra not in extras:
            found.errors.append(f"{src}: core_extras: unknown core extra {extra!r}")
    if profile.ai_default is not None:
        if profile.ai_default not in HARNESSES:
            found.errors.append(
                f"{src}: ai.default: {profile.ai_default!r} is not a harness "
                f"({', '.join(HARNESSES)})"
            )
        elif profile.ai_default not in profile.items:
            found.errors.append(f"{src}: ai.default: {profile.ai_default!r} is not in items")
    if roster is not None and profile.mcp is not None:
        for name in profile.mcp.enable or ():
            if name not in roster:
                found.errors.append(f"{src}: mcp.enable: {name!r} is not in the MCP roster")
        for name in profile.mcp.override:
            if name not in roster:
                found.errors.append(f"{src}: mcp.override: {name!r} is not in the MCP roster")

    pms, oses = _pkg_managers(profile.requires), _oses(profile.requires)
    missing: list[str] = []
    for name in profile.items:
        key = resolve(manifest, name)
        if key is None:
            found.errors.append(f"{src}: items: unknown item {name!r}")
            continue
        item = manifest.items[key]
        if oses & _oses(item.requires) and not _installable(item, pms, oses, root):
            missing.append(key)
    if missing:
        found.warnings.append(
            f"{src}: no install method for {'/'.join(sorted(pms))}: {', '.join(missing)}"
        )


def check(root: Path) -> Findings:
    found = Findings()
    errors = found.errors
    manifest = load_manifest(root / "manifest.yaml", errors)
    tombstones = load_tombstones(root / "tombstones.yaml", errors)
    load_models(root / "ai" / "models.yaml", errors)
    roster = _roster(root, errors)

    bash = handlers.bash_functions(root)
    src = display(root / "manifest.yaml")
    for item in manifest.items.values():
        if item.config and item.config.handler and not handlers.defined(item.config.handler, bash):
            errors.append(
                f"{src}: {item.name}.config.handler: {item.config.handler} is not "
                "defined in scripts/handlers/*.sh"
            )
        for hook in item.post_install:
            if not handlers.defined(hook, bash):
                errors.append(
                    f"{src}: {item.name}.post_install: {hook} is not defined in "
                    "scripts/handlers/*.sh"
                )

    src = display(root / "tombstones.yaml")
    for stone in tombstones:
        for kind, name in stone.paths:
            if not tombstone_name_ok(name):
                errors.append(f"{src}: {stone.id}.{kind}: {name!r} must be a single path segment")

    for file in sorted(profiles.directory(root).glob("*.yaml")):
        if file.name.startswith("."):
            continue
        profile = load_profile(file, errors)
        _check_profile(file, profile, manifest, roster, root, found)
    return found
