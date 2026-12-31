"""Where ``config.handler`` and ``post_install`` names are implemented, and running them.

A name in PYTHON_HANDLERS runs in-process; any other must be a function defined in
scripts/handlers/*.sh, run through scripts/handler-run.sh.
"""

from __future__ import annotations

import importlib
import os
import re
import tempfile
from collections.abc import Callable
from pathlib import Path

from dotcli.core import changes, paths, proc, ui
from dotcli.core.errors import DotError


def _python(module: str, attr: str) -> Callable[[], object]:
    """A handler imported on first call, so the registry costs nothing to load."""

    def call() -> object:
        return getattr(importlib.import_module(module), attr)()

    return call


PYTHON_HANDLERS: dict[str, Callable[[], object]] = {
    "install_ai_claude": _python("dotcli.ai.install", "install_claude"),
    "install_ai_grok": _python("dotcli.ai.install", "install_grok"),
    "install_ai_opencode": _python("dotcli.ai.install", "install_opencode"),
    "install_ai_antigravity": _python("dotcli.ai.install", "install_antigravity"),
    "install_ai_topsoil": _python("dotcli.ai.install", "install_topsoil"),
    "generate_mcp_configs": _python("dotcli.ai.install", "generate_mcp_configs"),
    "install_sbx_config": _python("dotcli.sb.service", "install"),
}

_ran: set[str] = set()

_DEFINITION = re.compile(
    r"^(?:function\s+([A-Za-z_][A-Za-z0-9_]*)|([A-Za-z_][A-Za-z0-9_]*)\s*\(\))", re.MULTILINE
)


def bash_handlers(root: Path) -> dict[str, Path]:
    """Functions defined at the start of a line in scripts/handlers/*.sh, and their
    file; the first file in name order wins."""
    found: dict[str, Path] = {}
    for script in sorted((root / "scripts" / "handlers").glob("*.sh")):
        for match in _DEFINITION.finditer(script.read_text(errors="replace")):
            found.setdefault(match.group(1) or match.group(2), script)
    return found


def bash_functions(root: Path) -> set[str]:
    return set(bash_handlers(root))


def defined(name: str, bash: set[str]) -> bool:
    return name in PYTHON_HANDLERS or name in bash


def ran(name: str) -> bool:
    return name in _ran


def run_bash(root: Path, file: Path, function: str, *args: str) -> bool:
    """Run one bash handler function; the changes it notes join this run's."""
    fd, name = tempfile.mkstemp(prefix="dot-changes.")
    os.close(fd)
    changes_file = Path(name)
    env = {"DOTFILES_DIR": str(root), changes.CHANGES_FILE: str(changes_file)}
    try:
        code = proc.run(
            ["bash", root / "scripts" / "handler-run.sh", file, function, *args],
            env=env,
            check=False,
        )
        changes.RECORDER.read_file(changes_file)
    finally:
        changes_file.unlink(missing_ok=True)
    return code == 0


def run_once(name: str, *, root: Path | None = None) -> bool:
    """Run a handler unless it already ran in this process, however many items or
    callers name it. False when it fails or is not defined anywhere."""
    if name in _ran:
        return True
    _ran.add(name)
    if name in PYTHON_HANDLERS:
        try:
            PYTHON_HANDLERS[name]()
        except DotError as err:
            ui.warn(err.message)
            return False
        except Exception as err:
            ui.warn(f"{name} failed: {err}")
            return False
        return True
    root = root or paths.dotfiles_dir()
    file = bash_handlers(root).get(name)
    if file is None:
        ui.warn(f"Handler function not defined: {name}")
        return False
    return run_bash(root, file, name)
