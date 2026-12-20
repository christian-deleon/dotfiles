"""What kind of host this is: the ``requires:`` predicates and the package manager."""

from __future__ import annotations

import functools
import re
import shutil
import sys
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path

from dotcli.engine import release

PROC_VERSION = Path("/proc/version")
OS_RELEASE = Path("/etc/os-release")
PAM_DIR = Path("/etc/pam.d")
OMARCHY_SYSTEM_DIR = Path("/usr/share/omarchy")
"""Where the Omarchy package installs; older installs only have ``~/.local/share/omarchy``."""
SANDBOX_MARKER = Path("/etc/sandbox-persistent.sh")
"""In every Docker Sandbox image; its environment variables are unset while kits install."""
PLATFORM = sys.platform

_AMAZON_ID = re.compile(r'^ID="?amzn"?$', re.MULTILINE)


def _read(path: Path) -> str:
    try:
        return path.read_text(errors="replace")
    except OSError:
        return ""


def _fprintd() -> bool:
    if not PAM_DIR.is_dir():
        return False
    for entry in PAM_DIR.iterdir():
        try:
            if entry.is_file() and b"pam_fprintd.so" in entry.read_bytes():
                return True
        except OSError:
            continue
    return False


DETECTORS: dict[str, Callable[[], bool]] = {
    "linux": lambda: not PLATFORM.startswith("darwin"),
    "darwin": lambda: PLATFORM.startswith("darwin"),
    "wsl": lambda: "microsoft" in _read(PROC_VERSION).lower(),
    "amazonlinux": lambda: bool(_AMAZON_ID.search(_read(OS_RELEASE))),
    "omarchy": lambda: (
        OMARCHY_SYSTEM_DIR.is_dir() or (Path.home() / ".local/share/omarchy").is_dir()
    ),
    "hyprland": lambda: shutil.which("Hyprland") is not None,
    "fprintd": _fprintd,
    "sandbox": lambda: SANDBOX_MARKER.exists(),
    "x86_64": lambda: release.host()[1] == "x86_64",
    "aarch64": lambda: release.host()[1] == "aarch64",
}


def detect_pkg_manager(
    *, platform: str | None = None, which: Callable[[str], str | None] = shutil.which
) -> str:
    """brew, arch, apt, dnf or unknown."""
    if (platform or PLATFORM).startswith("darwin"):
        return "brew"
    for command, manager in (("pacman", "arch"), ("apt-get", "apt"), ("dnf", "dnf")):
        if which(command):
            return manager
    return "unknown"


class Host:
    """Predicate answers, each detected once.

    ``facts`` fixes the answers instead (any predicate it leaves out is false), for
    planning on behalf of another host and for tests.
    """

    def __init__(
        self, facts: Mapping[str, bool] | None = None, pkg_manager: str | None = None
    ) -> None:
        self._fixed = facts is not None
        self._memo: dict[str, bool] = dict(facts or {})
        self._pkg_manager = pkg_manager
        self._assumed: set[str] = set()

    def has(self, predicate: str) -> bool:
        """Unknown predicates are not met; the loaders reject them in the YAML."""
        if predicate not in self._memo:
            detect = DETECTORS.get(predicate)
            self._memo[predicate] = bool(detect and not self._fixed and detect())
        return self._memo[predicate]

    def assume(self, predicates: Iterable[str]) -> None:
        """Treat ``predicates`` as met, for a profile chosen although they were not detected."""
        for predicate in predicates:
            if not self.has(predicate):
                self._memo[predicate] = True
                self._assumed.add(predicate)

    @property
    def assumed(self) -> frozenset[str]:
        """The predicates ``assume`` overrode, not those that were met anyway."""
        return frozenset(self._assumed)

    def requires_met(self, predicates: Iterable[str]) -> bool:
        return all(self.has(p) for p in predicates)

    @property
    def pkg_manager(self) -> str:
        if self._pkg_manager is None:
            self._pkg_manager = detect_pkg_manager()
        return self._pkg_manager


@functools.cache
def current() -> Host:
    return Host()
