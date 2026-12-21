"""``dot self``: install, update and inspect dot itself and this machine's setup."""

from __future__ import annotations

import contextlib
import os
import shlex
from importlib.metadata import version as package_version
from pathlib import Path
from typing import TYPE_CHECKING

import click

from dotcli.core import paths, proc, ui
from dotcli.core.errors import FAILURE, DotError, Exit
from dotcli.main import DotGroup

if TYPE_CHECKING:
    from dotcli.engine.plan import Plan, Step


def _items(ctx: click.Context, param: click.Parameter, incomplete: str) -> list[str]:
    from dotcli.engine.model import load_manifest

    manifest = load_manifest(paths.dotfiles_dir() / "manifest.yaml", errors=[])
    return [name for name in sorted(manifest.items) if name.startswith(incomplete)]


FORCE_HELP = (
    "Install the profile although this host does not meet its requires. "
    "Updates keep reconciling it."
)


def _profiles(ctx: click.Context, param: click.Parameter, incomplete: str) -> list[str]:
    from dotcli.engine import profiles

    return [n for n in profiles.names(paths.dotfiles_dir()) if n.startswith(incomplete)]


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
    here = host.current()
    if not profiles.path(root, name).is_file():
        ui.out(f"Compatible:     NO — profiles/{name}.yaml not found")
    elif profiles.compatible(loaded := profiles.load(root, name), here):
        ui.out("Compatible:     yes")
    elif profiles.active_compatible(root, loaded, here):
        ui.out(f"Compatible:     forced — not detected: {', '.join(sorted(here.assumed))}")
    else:
        ui.out("Compatible:     NO — requirements not met on this host")


@profile.command("use")
@click.option("--force", is_flag=True, help=FORCE_HELP)
@click.argument("name", shell_complete=_profiles)
def profile_use(name: str, force: bool) -> None:
    """Install profile NAME's core extras and items and make it the active profile."""
    from dotcli.core import changes
    from dotcli.engine import host, machine

    ok = machine.install_profile(paths.dotfiles_dir(), name, host.current(), force=force)
    changes.RECORDER.report()
    if not ok:
        raise Exit(FAILURE)


@group.group(cls=DotGroup, invoke_without_command=True)
@click.pass_context
def lumos(ctx: click.Context) -> None:
    """Turn Lumos on or off for the active profile.

    The setting is machine-local. New interactive shells skip loading the plugin
    when it is off. With no subcommand, print whether Lumos loads.
    """
    if ctx.invoked_subcommand is None:
        _lumos_status()


@lumos.command("disable")
def lumos_disable() -> None:
    """Skip loading Lumos in new shells for the active profile."""
    from dotcli.engine import lumos as lumos_state

    name = lumos_state.disable(paths.dotfiles_dir())
    ui.out(f"Lumos disabled for profile {name}. New shells will skip it.")


@lumos.command("enable")
def lumos_enable() -> None:
    """Load Lumos again in new shells for the active profile."""
    from dotcli.engine import lumos as lumos_state

    name = lumos_state.enable(paths.dotfiles_dir())
    ui.out(f"Lumos enabled for profile {name}. New shells will load it.")


def _lumos_status() -> None:
    from dotcli.engine import lumos as lumos_state
    from dotcli.engine import profiles

    root = paths.dotfiles_dir()
    name = profiles.active_name(root)
    if not name:
        ui.out("No active profile (manual mode or never installed via picker)")
        return
    state = "off" if lumos_state.disabled(root, name) else "on"
    ui.out(f"Lumos: {state} (profile {name})")


@group.command()
@click.option(
    "--profile",
    "profile_name",
    metavar="P",
    help="Install this profile.",
    shell_complete=_profiles,
)
@click.option("--force", is_flag=True, help=FORCE_HELP)
@click.option("--dry-run", is_flag=True, help="Show the plan; change nothing.")
@click.option(
    "--tools-only", is_flag=True, help="Install the ITEMs' tools; skip configs and hooks."
)
@click.argument("items", nargs=-1, shell_complete=_items)
def install(
    profile_name: str | None, force: bool, dry_run: bool, tools_only: bool, items: tuple[str, ...]
) -> None:
    """Install ITEMs, a profile, or what the picker selects.

    ITEMs (aliases such as rg or nvim work) install within the active profile. With
    --profile, set up core config, install that profile and make it active. With
    neither, pick a profile (or items) on a terminal; the picker also lists profiles
    whose requirements were not detected, and picking one forces it. With --dry-run,
    show what would happen instead: with neither ITEMs nor --profile, for the active
    profile's items, as `dot self update` reconciles them. Exits 1 when an item fails (or would).
    """
    from dotcli.core import changes
    from dotcli.engine import host, install, machine, profiles

    if profile_name and items:
        raise click.UsageError("give ITEMs or --profile, not both")
    if tools_only and not items:
        raise click.UsageError("--tools-only needs ITEMs")
    if force and not profile_name:
        raise click.UsageError("--force needs --profile")
    if dry_run:
        _plan(profile_name, items, force)
        return
    root = paths.dotfiles_dir()
    here = host.current()
    if items:
        ok = install.install_items(
            items, root=root, host=here, profile=profiles.active(root), tools_only=tools_only
        )
    else:
        from dotcli.engine import gitops

        if not profile_name and not ui.interactive():
            raise click.UsageError("no terminal for the picker: give ITEMs or --profile")
        if not gitops.ensure_clean(root):
            raise Exit(FAILURE)
        machine.core_config(root, here)
        choice = profile_name or machine.pick_profile(root, here)
        force = force or not profile_name
        if choice is None:
            ui.warn("No selection made")
            raise Exit(FAILURE)
        if choice == "manual":
            ok = machine.install_manual(root, here)
        else:
            ok = machine.install_profile(root, choice, here, force=force)
    changes.RECORDER.report()
    if not ok:
        raise Exit(FAILURE)


def _plan(profile_name: str | None, items: tuple[str, ...], force: bool = False) -> None:
    from dotcli.engine import host, profiles
    from dotcli.engine.model import load_manifest
    from dotcli.engine.plan import build_plan

    root = paths.dotfiles_dir()
    here = host.current()
    if profile_name:
        allow = profiles.for_install(root, profile_name, here, force=force)
        names, title = allow.items, f"profile {profile_name}"
    elif items:
        allow = profiles.active(root)
        names, title = items, " ".join(items)
    else:
        active = profiles.active_name(root)
        if not active:
            raise click.UsageError("no profile is active: give ITEMs or --profile")
        allow = profiles.load(root, active)
        if not profiles.active_compatible(root, allow, here):
            raise DotError(f"Active profile '{active}' is not compatible with this host")
        names, title = allow.items, f"profile {active}"

    result = build_plan(
        load_manifest(root / "manifest.yaml"), names, host=here, root=root, profile=allow
    )
    _print_plan(result, title, allow.name if allow else None)
    if result.failed:
        raise Exit(FAILURE)


@group.command()
@click.option("--dry-run", is_flag=True, help="Show what would change; fetch nothing.")
@click.option("--resumed", type=click.Path(path_type=Path), hidden=True)
def update(dry_run: bool, resumed: Path | None) -> None:
    """Pull the dotfiles and bring this machine up to date.

    Pulls (stopping only if that fails), updates submodules, removes retired tools,
    installs the active profile's missing items, upgrades auto-updating releases,
    refreshes the AI harnesses and env overlay, then prints what changed.
    """
    from dotcli.engine import update as engine

    root = paths.dotfiles_dir()
    if dry_run:
        _update_plan(root)
        return
    engine.update(root, resumed=resumed)


def _update_plan(root: Path) -> None:
    from dotcli.engine import host, install, profiles

    ui.out(f"Would pull {root} and update its submodules.")
    for _, target in install.pending_tombstones(root, host.current()):
        ui.out(f"Would remove {target}")
    if profiles.active_name(root):
        with contextlib.suppress(Exit):
            _plan(None, ())
    else:
        ui.out("No active profile to reconcile.")
    ui.out("Would check auto-updating releases and refresh the AI harnesses.")


@group.command(hidden=True)
@click.option("--force", is_flag=True, help="Install even when the binary is on PATH.")
@click.argument("name")
@click.argument("spec")
def release(name: str, spec: str, force: bool) -> None:
    """Install NAME from the release SPEC (JSON, as manifest install.release).

    For scripts/tools installers whose host has no package. Exits 1 on failure.
    """
    from dotcli.engine import release as releases
    from dotcli.engine.model import Install, Item, parse_release

    item = Item(name, "", Install(release=parse_release(spec)))
    if not releases.install_item(item, force=force):
        raise Exit(FAILURE)


@group.command()
def edit() -> None:
    """Open the dotfiles checkout in $EDITOR (vim when unset)."""
    editor = os.environ.get("EDITOR") or "vim"
    raise Exit(proc.run([*shlex.split(editor), paths.dotfiles_dir()], check=False))


@group.command()
def doctor() -> None:
    """Report on dot's own setup; changes nothing. Exits 1 when something needs fixing."""
    from dotcli.core import op
    from dotcli.engine import host, machine, profiles

    root = paths.dotfiles_dir()
    rows: list[list[str]] = []
    bad = False

    def report(name: str, ok: bool, detail: str) -> None:
        nonlocal bad
        bad = bad or not ok
        rows.append(["ok" if ok else "!!", name, detail])

    uv = proc.which("uv") or proc.which(str(Path.home() / ".local" / "bin" / "uv"))
    report("uv", uv is not None, uv or "missing — run ./install.sh")

    link = paths.bin_dir() / "dot"
    want = root / "bin" / "dot"
    if link.is_symlink() and link.resolve() == want.resolve():
        report("dot link", True, f"{link} -> {want}")
    elif link.is_symlink():
        report("dot link", False, f"{link} -> {link.readlink()} (want {want})")
    else:
        report("dot link", False, f"{link} missing — run dot self update")

    wto = paths.bin_dir() / "wto"
    if machine.retired_wto(wto, root):
        report("stale wto link", False, f"{wto} — dot self update removes it")

    name = profiles.active_name(root)
    if not name:
        report("profile", True, "none active")
    elif not profiles.path(root, name).is_file():
        report(f"profile {name}", False, f"profiles/{name}.yaml not found")
    elif profiles.active_compatible(root, profiles.load(root, name), host.current()):
        report(f"profile {name}", True, "compatible")
    else:
        report(f"profile {name}", False, "requirements not met on this host")

    if proc.which("op"):
        session = op.session()
        report("1Password", True, "signed in" if session else "no session (secrets skipped)")

    if proc.which("sbx"):
        from dotcli.sb import sbx

        report("sbx policy", *sbx.policy_check())

    ui.out(ui.table(rows))
    if bad:
        raise Exit(FAILURE)


@group.command()
@click.argument("query", required=False, default="")
def aliases(query: str) -> None:
    """Browse the shell aliases and functions with fzf; Enter copies the name."""
    from dotcli import aliases as browser

    browser.browse(paths.dotfiles_dir(), query)


@group.command()
def completion() -> None:
    """Print the bash completion script (completions.d/dot.sh caches it)."""
    from dotcli import completion as script

    click.echo(script.source(), nl=False)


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
