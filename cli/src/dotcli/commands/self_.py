"""``dot self``: install, update and inspect dot itself and this machine's setup."""

from __future__ import annotations

from importlib.metadata import version as package_version
from typing import TYPE_CHECKING

import click

from dotcli.core import paths, ui
from dotcli.core.errors import FAILURE, DotError, Exit
from dotcli.main import DotGroup

if TYPE_CHECKING:
    from dotcli.engine.plan import Plan, Step


@click.group(cls=DotGroup)
def group() -> None:
    """Install, update and inspect dot and this machine's setup."""


@group.command()
def version() -> None:
    """Print dot's version and the checkout it runs from."""
    click.echo(f"dot {package_version('dotcli')} ({paths.dotfiles_dir()})")


@group.command()
def check() -> None:
    """Check manifest, profiles, tombstones and models against their schemas and each other.

    Exits 1 when anything is wrong, after listing every problem. Warnings (a profile item
    with no install method on that profile's hosts) do not fail the check.
    """
    from dotcli.engine.check import check as run_check

    found = run_check(paths.dotfiles_dir())
    for warning in found.warnings:
        ui.warn(f"warning: {warning}")
    for error in found.errors:
        ui.warn(error)
    if found.errors:
        raise Exit(FAILURE)
    suffix = f" ({len(found.warnings)} warnings)" if found.warnings else ""
    ui.out(f"All checks passed{suffix}")


@group.group(cls=DotGroup)
def profile() -> None:
    """List and inspect the machine profiles in profiles/."""


@profile.command("list")
def profile_list() -> None:
    """List profiles, marking those this host can use and the active one."""
    from dotcli.engine import host, profiles

    root = paths.dotfiles_dir()
    active = profiles.active_name(root)
    for name in profiles.names(root):
        prof = profiles.load(root, name)
        marker = " ✓" if profiles.compatible(prof, host.current()) else ""
        if name == active:
            marker += " ★"
        ui.out(f"  {name:<25} — {prof.description}{marker}")
    ui.out()
    ui.out("  ✓ = compatible with this host")
    ui.out("  ★ = currently active")


@profile.command("show")
def profile_show() -> None:
    """Print the active profile and whether this host meets its requirements."""
    from dotcli.engine import host, profiles

    root = paths.dotfiles_dir()
    name = profiles.active_name(root)
    if not name:
        ui.out("No active profile (manual mode or never installed via picker)")
        return
    ui.out(f"Active profile: {name}")
    if not profiles.path(root, name).is_file():
        ui.out(f"Compatible:     NO — profiles/{name}.yaml not found")
    elif profiles.compatible(profiles.load(root, name), host.current()):
        ui.out("Compatible:     yes")
    else:
        ui.out("Compatible:     NO — requirements not met on this host")


@group.command()
@click.option("--profile", "profile_name", metavar="P", help="Plan this profile's items.")
@click.argument("items", nargs=-1)
def plan(profile_name: str | None, items: tuple[str, ...]) -> None:
    """Show what an install would do on this host, without changing anything.

    With ITEMs (aliases such as rg or nvim work), plan those. With --profile, plan that
    profile as installing it would. With neither, plan the active profile's items, as
    `dot self update` reconciles them. Exits 1 when the install would: unknown items or
    an AI harness the active profile leaves out.
    """
    from dotcli.engine import host, profiles
    from dotcli.engine.model import load_manifest
    from dotcli.engine.plan import build_plan

    if profile_name and items:
        raise click.UsageError("give ITEMs or --profile, not both")
    root = paths.dotfiles_dir()
    here = host.current()
    if profile_name:
        allow = profiles.for_install(root, profile_name, here)
        names, title = allow.items, f"profile {profile_name}"
    elif items:
        allow = profiles.active(root)
        names, title = items, " ".join(items)
    else:
        active = profiles.active_name(root)
        if not active:
            raise click.UsageError("no profile is active: give ITEMs or --profile")
        allow = profiles.load(root, active)
        if not profiles.compatible(allow, here):
            raise DotError(f"Active profile '{active}' is not compatible with this host")
        names, title = allow.items, f"profile {active}"

    result = build_plan(
        load_manifest(root / "manifest.yaml"), names, host=here, root=root, profile=allow
    )
    _print_plan(result, title, allow.name if allow else None)
    if result.failed:
        raise Exit(FAILURE)


def _install_cell(step: Step, pm: str) -> str:
    from dotcli.engine.plan import Method

    choice = step.install
    if choice is None:
        return ""
    match choice.method:
        case Method.PACKAGE:
            return f"{pm}: {choice.package}"
        case Method.RELEASE:
            return f"release, else {choice.script.name}" if choice.script else "release"
        case Method.SCRIPT:
            return f"script: {choice.script.name if choice.script else ''}"
        case None:
            return f"no method for {pm}"


def _config_cell(step: Step) -> str:
    config = step.item.config
    if config is None:
        return ""
    if config.type == "stow":
        return f"stow {step.item.config_package}"
    return f"handler {config.handler}"


def _print_plan(result: Plan, title: str, profile_name: str | None) -> None:
    from dotcli.engine.plan import Status

    rows = [["ITEM", "KIND", "STATE", "INSTALL", "CONFIG"]]
    for step in result.steps:
        item = step.item
        if step.status == Status.SKIPPED:
            rows.append(
                [item.name, item.kind, f"skipped: requires {', '.join(item.requires)}", "", ""]
            )
            continue
        if step.status == Status.REFUSED:
            rows.append(
                [item.name, item.kind, f"refused: not in profiles/{profile_name}.yaml", "", ""]
            )
            continue
        state = "-" if step.present is None else "installed" if step.present else "missing"
        rows.append(
            [
                item.name,
                item.kind,
                state,
                _install_cell(step, result.pkg_manager),
                _config_cell(step),
            ]
        )
    ui.out(f"Plan for {title} ({result.pkg_manager}):")
    ui.out(ui.table(rows))
    if result.hooks:
        ui.out("Post-install: " + ", ".join(f"{h.name} ({h.item})" for h in result.hooks))
    if result.unknown:
        ui.out("Unknown items: " + ", ".join(result.unknown))
