"""The host's package manager, and the tools the installer needs before it can link."""

from __future__ import annotations

import os
from collections.abc import Sequence
from pathlib import Path

from dotcli.core import net, paths, proc, ui

HOMEBREW_INSTALLER = "https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh"
OMADOT_URL = "https://raw.githubusercontent.com/tomhayes/omadot/main/omadot"

_tried_stow = False
_apt_updated = False


def path_prepend(directory: Path | str) -> None:
    """Put ``directory`` first on this process's PATH (and its children's)."""
    entries = os.environ.get("PATH", "").split(os.pathsep)
    if str(directory) not in entries:
        os.environ["PATH"] = os.pathsep.join([str(directory), *entries])


def _ok(cmd: list[str]) -> bool:
    return proc.run(cmd, check=False) == 0


def install(pm: str, packages: Sequence[str]) -> bool:
    """Install ``packages`` in one package-manager call, so one sudo prompt covers them.

    Brew values of the form ``--cask <name>`` go in a separate ``brew install --cask``.
    """
    if not packages:
        return True
    match pm:
        case "brew":
            if not ensure_homebrew():
                return False
            casks = [p.removeprefix("--cask ") for p in packages if p.startswith("--cask ")]
            formulas = [p for p in packages if not p.startswith("--cask ")]
            ok = True
            if formulas:
                ok = _ok(["brew", "install", *formulas]) and ok
            if casks:
                ok = _ok(["brew", "install", "--cask", *casks]) and ok
            return ok
        case "arch":
            if proc.which("yay"):
                return _ok(["yay", "-S", "--noconfirm", "--needed", *packages])
            return _ok(["sudo", "pacman", "-S", "--noconfirm", "--needed", *packages])
        case "apt":
            _apt_update()
            return _ok(["sudo", "apt-get", "install", "-y", *packages])
        case "dnf":
            return _ok(["sudo", "dnf", "install", "-y", *packages])
        case _:
            ui.warn(f"Unknown package manager: {pm}")
            return False


def _apt_update() -> None:
    """Read the package lists once per process: fresh images ship without them. A list
    that fails leaves the others usable, so the install still runs."""
    global _apt_updated
    if _apt_updated:
        return
    _apt_updated = True
    if not _ok(["sudo", "apt-get", "update"]):
        ui.warn("apt-get update failed for some lists — installing from the rest")


def ensure_homebrew() -> bool:
    if proc.which("brew"):
        return True
    ui.info("Installing Homebrew...")
    proc.run(["/bin/bash", "-c", f'/bin/bash -c "$(curl -fsSL {HOMEBREW_INSTALLER})"'], check=False)
    for prefix in (Path("/opt/homebrew"), Path("/usr/local")):
        if (prefix / "bin" / "brew").is_file():
            path_prepend(prefix / "sbin")
            path_prepend(prefix / "bin")
            break
    if proc.which("brew"):
        ui.info("Homebrew installed")
        return True
    ui.warn("Homebrew installation failed")
    return False


def ensure_stow(pm: str) -> None:
    """Install GNU Stow once per process when it is missing. Amazon Linux 2023 does
    not package it; configs are then linked directly."""
    global _tried_stow
    if proc.which("stow") or _tried_stow:
        return
    _tried_stow = True
    ui.info("Installing GNU Stow...")
    if pm == "dnf":
        proc.capture(["sudo", "dnf", "install", "-y", "stow"], check=False, stderr=True)
    else:
        install(pm, ["stow"])
    if proc.which("stow"):
        ui.info("GNU Stow installed")
    else:
        ui.info("GNU Stow not available — configs will be symlinked directly")


def ensure_omadot() -> None:
    """Download omadot into the bin dir when stow is here and omadot is not."""
    if proc.which("omadot") or not proc.which("stow"):
        return
    ui.info("Installing omadot...")
    directory = paths.bin_dir()
    directory.mkdir(parents=True, exist_ok=True)
    try:
        net.download(OMADOT_URL, directory / "omadot")
    except OSError as err:
        ui.warn(f"Could not download omadot: {err}")
        return
    (directory / "omadot").chmod(0o755)
    path_prepend(directory)
    ui.info(f"Installed omadot to {directory / 'omadot'}")
