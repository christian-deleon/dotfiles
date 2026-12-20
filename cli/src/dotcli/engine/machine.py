"""Setting up this machine: core config, core extras, and the profile and manual installs."""

from __future__ import annotations

import os
import shutil
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from dotcli.core import changes, fs, paths, proc, ui
from dotcli.engine import gitops, install, profiles
from dotcli.engine.host import Host
from dotcli.engine.model import HARNESSES, Profile, load_manifest

SHELL_FILES = (".commonrc", ".aliases", ".functions")
COMMONRC_LINE = '[[ -f "$HOME/.commonrc" ]] && source "$HOME/.commonrc"'
BASHRC_LINE = '[[ -f "$HOME/.bashrc" ]] && source "$HOME/.bashrc"'
LEGACY_ROOTS = ("dotfiles",)
# Besides home itself, the folders whose nested links historically pointed into the checkout.
LEGACY_SCAN = (".config", ".local", ".ssh", ".tmux", ".vim", ".cursor", ".vscode", ".warp")
MANUAL = "Manual selection — pick items individually"


def platform() -> str:
    return sys.platform


def _darwin() -> bool:
    return platform().startswith("darwin")


def _link(root: Path, src: Path, dest: Path) -> None:
    fs.link_file(
        src,
        dest,
        root=root,
        home=Path.home(),
        backup_dir=paths.backup_dir(),
        changes=changes.RECORDER,
    )


def _backup(root: Path, path: Path) -> None:
    fs.backup(path, root=root, home=Path.home(), backup_dir=paths.backup_dir())


# ─── Core config ──────────────────────────────────────────────────────────────


def install_shell_config(root: Path) -> None:
    """Link the shell files and make the system-owned ~/.bashrc source .commonrc."""
    home = Path.home()
    for name in SHELL_FILES:
        if (root / name).is_file():
            _link(root, root / name, home / name)
        else:
            ui.warn(f"File not found: {name}")

    bashrc = home / ".bashrc"
    if bashrc.is_symlink() and not bashrc.exists():
        _backup(root, bashrc)
        bashrc.unlink()
        if (root / ".bashrc").is_file():
            shutil.copyfile(root / ".bashrc", bashrc)
            changes.RECORDER.note("restored ~/.bashrc")
            ui.info("Restored ~/.bashrc from repo (was a broken symlink)")
    if not bashrc.is_file():
        if (root / ".bashrc").is_file():
            shutil.copyfile(root / ".bashrc", bashrc)
            changes.RECORDER.note("installed ~/.bashrc")
            ui.info("Installed ~/.bashrc from repo")
        else:
            ui.warn(f"No ~/.bashrc found — copy the reference from {root}/.bashrc")
    elif ".commonrc" not in bashrc.read_text(errors="replace"):
        with bashrc.open("a") as handle:
            handle.write(f"\n# Dotfiles customizations\n{COMMONRC_LINE}\n")
        changes.RECORDER.note("added .commonrc source line to ~/.bashrc")
        ui.info("Added commonrc source line to ~/.bashrc")

    if _darwin():
        profile = home / ".bash_profile"
        if not (profile.is_file() and ".bashrc" in profile.read_text(errors="replace")):
            with profile.open("a") as handle:
                handle.write(f"\n# Load interactive bash config\n{BASHRC_LINE}\n")
            changes.RECORDER.note("added .bashrc source line to ~/.bash_profile")
            ui.info("Added .bashrc source line to ~/.bash_profile")


def retired_wto(link: Path, root: Path) -> bool:
    """A ~/.local/bin/wto link into a dotfiles checkout (this one or an older one)."""
    if not link.is_symlink():
        return False
    raw = link.readlink()
    target = raw if raw.is_absolute() else link.parent / raw
    if target.name != "wto" or target.parent.name != "bin":
        return False
    return fs.is_dotfiles_link(link, root) or (target.parent.parent / "manifest.yaml").is_file()


def link_dot_cli(root: Path) -> None:
    """Put ``dot`` on PATH as bin/dot, and remove the retired ``wto`` link."""
    bins = paths.bin_dir()
    bins.mkdir(parents=True, exist_ok=True)
    if fs.ensure_link(
        root / "bin" / "dot", bins / "dot", home=Path.home(), changes=changes.RECORDER
    ):
        ui.info(f"Linked dot CLI to {fs.tilde(bins / 'dot', Path.home())}")
    wto = bins / "wto"
    if retired_wto(wto, root):
        wto.unlink()
        changes.RECORDER.note(f"removed {fs.tilde(wto, Path.home())}")


def clean_stale_links(root: Path) -> None:
    """Remove ~/.config links into the checkout whose target is gone (dropped stow
    packages)."""
    config = Path.home() / ".config"
    if not config.is_dir():
        return
    real = os.path.realpath(root)
    for link in sorted(config.iterdir()):
        if not link.is_symlink():
            continue
        resolved = os.path.realpath(link)
        if resolved.startswith(f"{real}/") and not Path(resolved).exists():
            ui.info(f"Removing stale dotfile symlink: {link}")
            link.unlink()
            changes.RECORDER.note(f"removed stale link {link}")


def _links(top: Path, depth: int) -> list[Path]:
    found: list[Path] = []
    try:
        entries = sorted(top.iterdir())
    except OSError:
        return found
    for entry in entries:
        if entry.is_symlink():
            found.append(entry)
        elif depth > 1 and entry.is_dir():
            found.extend(_links(entry, depth - 1))
    return found


def migrate_legacy_links(root: Path) -> None:
    """Repair links left from a checkout move (~/dotfiles → this checkout): remap when
    the new target exists, remove when still dangling."""
    home = Path.home()
    for legacy_name in LEGACY_ROOTS:
        legacy = home / legacy_name
        if legacy.is_dir() and legacy.resolve() == root.resolve():
            continue
        scanned = fixed = removed = 0
        tops = [home, *(home / name for name in LEGACY_SCAN if not (home / name).is_symlink())]
        for link in dict.fromkeys(link for top in tops for link in _links(top, 3)):
            raw = str(link.readlink())
            if raw != str(legacy) and not raw.startswith(f"{legacy}/"):
                continue
            scanned += 1
            new_target = Path(str(root) + raw.removeprefix(str(legacy)))
            if new_target.exists():
                fs.symlink(new_target, link)
                ui.info(f"Migrated {fs.tilde(link, home)} → {fs.tilde(new_target, home)}")
                changes.RECORDER.note(f"remapped {fs.tilde(link, home)}")
                fixed += 1
            elif not link.exists():
                link.unlink()
                ui.info(f"Removed dangling legacy link {fs.tilde(link, home)}")
                changes.RECORDER.note(f"removed {fs.tilde(link, home)}")
                removed += 1
        if scanned:
            ui.info(
                f"Legacy path migration: {fixed} remapped, {removed} removed ({scanned} scanned)"
            )


def core_config(root: Path, host: Host) -> None:
    """What every install sets up, whatever the profile."""
    ui.info("Core Config")
    clean_stale_links(root)
    install.apply_tombstones(root, host)
    migrate_legacy_links(root)
    install_shell_config(root)
    if _darwin() and (root / ".gitconfig.dotfiles").is_file():
        _link(root, root / ".gitconfig.dotfiles", Path.home() / ".gitconfig")
    link_dot_cli(root)
    gitops.push_on_demand(root)


# ─── Core extras ──────────────────────────────────────────────────────────────


def git_submodules(root: Path, profile: Profile | None = None) -> None:
    """Initialize .ssh (unless the profile skips ssh-config) and tpm."""
    gitops.ensure_ssh_auth_sock()
    want_ssh = profile is None or "ssh-config" in profile.core_extras
    ui.info("Initializing critical submodules (.ssh, tpm)...")
    if not proc.ok(
        ["git", "-C", root, "submodule", "sync", "--recursive", ".ssh", ".tmux/plugins/tpm"]
    ):
        proc.ok(["git", "-C", root, "submodule", "sync", "--recursive", ".ssh"])
    failed = False
    if not want_ssh:
        ui.info("Profile has no ssh-config — skipping the .ssh submodule")
    elif (
        proc.run(
            ["git", "-C", root, "submodule", "update", "--init", "--recursive", ".ssh"], check=False
        )
        == 0
    ):
        ui.info("SSH config submodule initialized")
        if not gitops.checkout_branch(root, ".ssh"):
            ui.warn("Could not check out branch in .ssh")
    else:
        failed = True
        ui.warn("SSH submodule failed to fetch (is 1Password SSH agent unlocked?)")
        ui.warn(f"Run: SSH_AUTH_SOCK=… git -C {root} submodule update --init .ssh")

    tpm = proc.capture(
        ["git", "-C", root, "submodule", "update", "--init", "--recursive", ".tmux/plugins/tpm"],
        check=False,
        stderr=True,
    )
    if tpm.returncode == 0:
        ui.info("tmux tpm submodule initialized")
        (Path.home() / ".tmux").mkdir(exist_ok=True)
        fs.ensure_link(
            root / ".tmux" / "plugins",
            Path.home() / ".tmux" / "plugins",
            home=Path.home(),
            changes=changes.RECORDER,
        )
    if failed:
        ui.warn("Some submodules failed — continuing")
    gitops.restore_deleted(root, ".ssh")


def git_config(root: Path, profile: Profile | None = None) -> None:
    """Link the shared .gitconfig and write ~/.gitconfig.local.

    Name and email come from the profile's ``git:`` block when it has one, else from
    prompts. Signing is always asked, so it is never set without a terminal.
    """
    if (root / ".gitconfig.dotfiles").is_file():
        _link(root, root / ".gitconfig.dotfiles", Path.home() / ".gitconfig")
    else:
        ui.warn(".gitconfig.dotfiles not found")
    local = Path.home() / ".gitconfig.local"
    identity = profile.git if profile else None
    if not ui.interactive():
        if local.is_file():
            return
        if identity is None:
            ui.warn(
                f"No terminal to ask for Git name/email — write {local} or rerun "
                "./install.sh in a terminal"
            )
            return
        local.write_text(_git_user(identity.name, identity.email))
        changes.RECORDER.note("wrote ~/.gitconfig.local")
        return
    if local.is_file():
        ui.info(f"Local Git config already exists at {local}")
        if not ui.confirm("Reconfigure Git settings?"):
            return
        _backup(root, local)
    if identity:
        name, email = identity.name, identity.email
    else:
        name = ui.ask("Enter your Git name: ")
        email = ui.ask("Enter your Git email: ")
    text = _git_user(name, email)
    if ui.confirm("Enable Git commit signing?"):
        ui.info("Which SSH agent for signing?")
        ui.info("  1) ssh-keygen (default)")
        ui.info("  2) 1Password SSH Agent")
        agent = ui.ask("Choice (1 or 2): ")
        key = ui.ask("Enter your Git public signing key: ")
        program = "ssh-keygen"
        if agent == "2":
            program = (
                "/Applications/1Password.app/Contents/MacOS/op-ssh-sign"
                if _darwin()
                else "/opt/1Password/op-ssh-sign"
            )
        text = (
            _git_user(name, email, key)
            + f'\n[gpg]\n    format = ssh\n[gpg "ssh"]\n    program = {program}\n'
            "[commit]\n    gpgsign = true\n"
        )
        ui.info("Git signing enabled")
    else:
        ui.info("Git config created (signing disabled)")
    local.write_text(text)
    changes.RECORDER.note("wrote ~/.gitconfig.local")


def _git_user(name: str, email: str, signing_key: str | None = None) -> str:
    text = f"[user]\n    name = {name}\n    email = {email}\n"
    return text + f"    signingkey = {signing_key}\n" if signing_key else text


def ssh_config(root: Path, profile: Profile | None = None) -> None:
    """Generate ~/.ssh/config: this OS's 1Password agent, then the shared submodule."""
    ssh = Path.home() / ".ssh"
    if not ssh.is_dir():
        ssh.mkdir(parents=True)
        ssh.chmod(0o700)
    sock = (
        "~/Library/Group Containers/2BUA8C4S2C.com.1password/t/agent.sock"
        if _darwin()
        else "~/.1password/agent.sock"
    )
    want = (
        "# Machine-local SSH config (generated by dotfiles install.sh)\n"
        "# Override IdentityAgent for this OS\n"
        "Host *\n"
        f'  IdentityAgent "{sock}"\n'
        "\n"
        "# Shared config from dotfiles submodule\n"
        f"Include {root}/.ssh/config\n"
    )
    cfg = ssh / "config"
    if cfg.is_file() and not cfg.is_symlink() and cfg.read_text() == want:
        cfg.chmod(0o600)
        ui.info(".ssh/config already generated")
    else:
        _backup(root, cfg)
        cfg.unlink(missing_ok=True)
        cfg.write_text(want)
        cfg.chmod(0o600)
        changes.RECORDER.note("generated ~/.ssh/config")
        ui.info("Generated .ssh/config")
    if not (root / ".ssh" / "config").is_file():
        ui.warn(
            "SSH submodule not populated yet — Include will resolve after: "
            f"git -C {root} submodule update --init .ssh"
        )


def omarchy_themes(root: Path, profile: Profile | None = None) -> None:
    """Pick the Omarchy theme submodules to check out."""
    themes = gitops.theme_submodules(root)
    if not themes:
        return
    if not ui.interactive():
        ui.info("Omarchy themes available (use dot theme update to install later):")
        for theme in themes:
            ui.info(f"  {theme}")
        return
    ui.info("Select Omarchy themes to install (skip to install later with: dot theme update)")
    chosen = ui.pick_many("Themes:", themes)
    if not chosen:
        ui.info("No themes selected — use dot theme update later")
        return
    selected = [f"{gitops.THEMES}/{themes[i]}" for i in chosen]
    ui.info(f"Installing {len(selected)} theme(s)...")
    if proc.run(["git", "-C", root, "submodule", "update", "--init", *selected], check=False) == 0:
        ui.info(f"Installed {len(selected)} theme(s)")
    else:
        ui.warn("Some themes failed to install — try dot theme update")


def default_terminal(root: Path, profile: Profile | None = None) -> None:
    if not proc.which("omarchy"):
        ui.warn("omarchy command not found — skipping default terminal setup")
        return
    current = proc.capture(["omarchy", "default", "terminal"], check=False, stderr=True)
    if current.stdout.strip() == "alacritty":
        ui.info("Default terminal already set to alacritty")
        return
    if proc.run(["omarchy", "default", "terminal", "alacritty"], check=False) == 0:
        changes.RECORDER.note("default terminal alacritty")
        ui.info("Set default terminal to alacritty")
    else:
        ui.warn("Failed to set default terminal to alacritty")


def ai_tool(root: Path, profile: Profile | None = None) -> None:
    """The profile's default AI CLI, or the picker when it has none."""
    from dotcli.ai import tool
    from dotcli.ai.target import Target

    tool.apply_default(Target.host(), picker=True)


type Extra = Callable[[Path, Profile | None], None]

EXTRAS: dict[str, Extra] = {
    "git-submodules": git_submodules,
    "git-config": git_config,
    "ssh-config": ssh_config,
    "ai-tool": ai_tool,
    "omarchy-themes": omarchy_themes,
    "default-terminal": default_terminal,
}
DEFERRED = "ai-tool"
"""Picks among the installed harnesses, so it runs after the items."""


def run_extras(root: Path, names: Sequence[str], profile: Profile | None) -> bool:
    """Run the named extras in table order, except the deferred one; True when it is
    among them."""
    wanted = set(names)
    for name in wanted - set(EXTRAS):
        ui.warn(f"Unknown core extra: {name}")
    for extra in profiles.CORE_EXTRAS:
        if extra.name in wanted and extra.name != DEFERRED:
            ui.info(f"{extra.name}...")
            try:
                EXTRAS[extra.name](root, profile)
            except OSError as err:
                ui.warn(f"{extra.name} failed — continuing ({err})")
    return DEFERRED in wanted


def _deferred(root: Path, profile: Profile | None) -> None:
    ui.info(f"{DEFERRED}...")
    EXTRAS[DEFERRED](root, profile)


# ─── Installs ─────────────────────────────────────────────────────────────────


def install_profile(root: Path, name: str, host: Host, *, force: bool = False) -> bool:
    """Core extras, items and hooks of a profile, then record it as active (also when
    an item failed, so updates keep reconciling it). With ``force``, a profile whose
    ``requires`` were not detected installs anyway, and updates keep treating it as met."""
    profile = profiles.for_install(root, name, host, force=force)
    os.environ["DOTFILES_PROFILE"] = name
    os.environ.pop("DOTFILES_PROFILE_FROM_STATE", None)
    ui.info(f"Installing profile: {name}")
    deferred = run_extras(root, profile.core_extras, profile) if profile.core_extras else False
    ok = True
    if profile.items:
        ui.info(f"Installing {len(profile.items)} items...")
        ok = install.install_items(profile.items, root=root, host=host, profile=profile)
    if deferred:
        _deferred(root, profile)
    profiles.state_file(root).write_text(f"{name}\n")
    profiles.set_override(root, name if host.assumed else None)
    ui.info(f"Profile '{name}' active — recorded in .active-profile")
    return ok


def install_manual(root: Path, host: Host) -> bool:
    """Pick core extras and items; records no profile."""
    if not ui.interactive():
        ui.warn("Manual selection needs a terminal — pass --profile <name>")
        return False
    active = profiles.active(root)
    labels = [f"{e.name} — {e.description}" for e in profiles.CORE_EXTRAS]
    preset = {i for i, e in enumerate(profiles.CORE_EXTRAS) if host.requires_met(e.preselect)}
    ui.info("Select core extras to set up (host-appropriate defaults pre-selected):")
    chosen = ui.pick_many("Core extras:", labels, selected=preset) or []
    deferred = run_extras(root, [profiles.CORE_EXTRAS[i].name for i in chosen], active)

    manifest = load_manifest(root / "manifest.yaml")
    names: list[str] = []
    item_labels: list[str] = []
    for name in sorted(manifest.items):
        item = manifest.items[name]
        if name in HARNESSES and active is not None and name not in active.items:
            continue
        if host.requires_met(item.requires):
            names.append(name)
            suffix = " (+ config)" if item.kind == "bundle" else ""
            item_labels.append(f"{name} — {item.description}{suffix}")
    ui.info("Select items to install ('(+ config)' installs the binary and links its config):")
    picked = ui.pick_many("Items:", item_labels) or []
    ok = True
    if picked:
        ok = install.install_items([names[i] for i in picked], root=root, host=host, profile=active)
    if deferred:
        _deferred(root, active)
    return ok


def pick_profile(root: Path, host: Host) -> str | None:
    """A profile's name, ``manual``, or None when cancelled. Profiles whose ``requires``
    were not detected come after the compatible ones and say what was missing."""
    detected: list[tuple[str, str]] = []
    undetected: list[tuple[str, str]] = []
    for name in profiles.names(root):
        profile = profiles.load(root, name)
        label = f"{name} — {profile.description}" if profile.description else name
        missing = profiles.unmet(profile, host)
        if missing:
            undetected.append((name, f"{label} (not detected: {', '.join(missing)})"))
        else:
            detected.append((name, label))
    if not detected:
        ui.info("No profile matches what was detected on this host; any can still be picked.")
    names = [n for n, _ in (*detected, *undetected)]
    labels = [label for _, label in (*detected, *undetected)]
    choice = ui.pick("What do you want to install?", [*labels, MANUAL])
    if choice is None:
        return None
    return names[choice] if choice < len(names) else "manual"
