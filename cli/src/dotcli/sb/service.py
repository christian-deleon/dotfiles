"""The bridge as a login service: a systemd user unit on Linux, a LaunchAgent on macOS.
``install`` is the ``sbx`` item's config step; ``ensure_running`` is what ``dot sb up``
does when the bridge does not answer."""

from __future__ import annotations

import os
import time
from pathlib import Path
from xml.sax.saxutils import escape

from dotcli.core import changes, fs, paths, proc, ui
from dotcli.engine import machine
from dotcli.sb import bridge, sbx

UNIT = "dot-sb-bridge.service"
LABEL = "dev.dotfiles.sb-bridge"


def _dot() -> Path:
    return paths.dotfiles_dir() / "bin/dot"


def _path_env() -> str:
    """PATH for the service: the folders of the tools ``dot`` runs, then the system's."""
    found: list[str] = []
    for tool in ("tmux", "git", "sbx", "op"):
        where = proc.which(tool)
        if where:
            found.append(str(Path(where).parent))
    found += ["/usr/local/bin", "/usr/bin", "/bin"]
    return ":".join(dict.fromkeys(found))


def unit_path() -> Path:
    return paths.xdg_config() / "systemd/user" / UNIT


def plist_path() -> Path:
    return Path.home() / "Library/LaunchAgents" / f"{LABEL}.plist"


def launchd_domain() -> str:
    return f"gui/{os.getuid()}"


def unit_text() -> str:
    return (
        "[Unit]\n"
        "Description=dot sb bridge: the host commands dot's sandboxes may run\n"
        "\n"
        "[Service]\n"
        f"ExecStart={_dot()} sb bridge serve\n"
        f"Environment=PATH={_path_env()}\n"
        "Restart=on-failure\n"
        "RestartSec=2\n"
        "\n"
        "[Install]\n"
        "WantedBy=default.target\n"
    )


def plist_text() -> str:
    args = "".join(
        f"    <string>{escape(a)}</string>\n" for a in (str(_dot()), "sb", "bridge", "serve")
    )
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" '
        '"http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
        '<plist version="1.0">\n<dict>\n'
        f"  <key>Label</key>\n  <string>{LABEL}</string>\n"
        f"  <key>ProgramArguments</key>\n  <array>\n{args}  </array>\n"
        "  <key>EnvironmentVariables</key>\n  <dict>\n"
        f"    <key>PATH</key>\n    <string>{escape(_path_env())}</string>\n  </dict>\n"
        "  <key>RunAtLoad</key>\n  <true/>\n"
        "  <key>KeepAlive</key>\n  <true/>\n"
        "</dict>\n</plist>\n"
    )


def _write(path: Path, text: str) -> bool:
    try:
        if path.read_text() == text:
            return False
    except OSError:
        pass
    path.parent.mkdir(parents=True, exist_ok=True)
    fs.atomic_write(path, text)
    changes.RECORDER.note(f"wrote {fs.tilde(path, Path.home())}")
    return True


def _linux() -> None:
    changed = _write(unit_path(), unit_text())
    if not proc.which("systemctl"):
        ui.warn(f"no systemctl: start the bridge yourself ({_dot()} sb bridge serve)")
        return
    if changed:
        proc.ok(["systemctl", "--user", "daemon-reload"])
    if not proc.ok(["systemctl", "--user", "is-enabled", "--quiet", UNIT]):
        if proc.ok(["systemctl", "--user", "enable", "--now", UNIT]):
            changes.RECORDER.note(f"enabled {UNIT}")
        else:
            ui.warn(f"could not enable {UNIT} (systemctl --user enable --now {UNIT})")
    elif changed:
        proc.ok(["systemctl", "--user", "try-restart", UNIT])


def _macos() -> None:
    plist = plist_path()
    changed = _write(plist, plist_text())
    target = f"{launchd_domain()}/{LABEL}"
    loaded = proc.ok(["launchctl", "print", target])
    if loaded and changed:
        proc.ok(["launchctl", "bootout", target])
        loaded = False
    if not loaded:
        if proc.ok(["launchctl", "bootstrap", launchd_domain(), str(plist)]):
            if not changed:
                changes.RECORDER.note(f"loaded {LABEL}")
        else:
            ui.warn(f"could not load {plist} (launchctl bootstrap {launchd_domain()} {plist})")


def install() -> None:
    """Run the bridge at login, and say when the global network policy defeats the
    sandboxes' allow lists. Switching that policy is left to the user: it stops running
    sandboxes and drops every global rule."""
    if not proc.which("sbx"):
        return
    if machine.platform().startswith("darwin"):
        _macos()
    else:
        _linux()
    denies, detail = sbx.policy_check()
    if not denies:
        ui.warn(f"sbx {detail}; dot's sandboxes expect it to deny them (docs/sandbox.md)")


def ensure_running(port: int) -> bool:
    """Whether the bridge answers, starting its service when it is installed."""
    if bridge.healthy(port):
        return True
    if machine.platform().startswith("darwin"):
        started = plist_path().is_file() and proc.ok(
            ["launchctl", "kickstart", f"{launchd_domain()}/{LABEL}"]
        )
    else:
        started = unit_path().is_file() and proc.ok(["systemctl", "--user", "start", UNIT])
    deadline = time.monotonic() + 5
    while started and time.monotonic() < deadline:
        if bridge.healthy(port):
            return True
        time.sleep(0.2)
    return False
