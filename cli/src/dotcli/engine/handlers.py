"""Where ``config.handler`` and ``post_install`` names are implemented.

A name in PYTHON_HANDLERS runs in-process; any other must be a function defined in
scripts/handlers/*.sh.
"""

from __future__ import annotations

import importlib
import re
from collections.abc import Callable
from pathlib import Path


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
    "generate_mcp_configs": _python("dotcli.ai.install", "generate_mcp_configs"),
}

_ran: set[str] = set()

_DEFINITION = re.compile(
    r"^(?:function\s+([A-Za-z_][A-Za-z0-9_]*)|([A-Za-z_][A-Za-z0-9_]*)\s*\(\))", re.MULTILINE
)


def run_once(name: str) -> None:
    """Run a handler unless it already ran in this process, however many items or
    callers name it."""
    if name in _ran:
        return
    _ran.add(name)
    PYTHON_HANDLERS[name]()


def bash_functions(root: Path) -> set[str]:
    """Functions defined at the start of a line in scripts/handlers/*.sh."""
    found: set[str] = set()
    for script in sorted((root / "scripts" / "handlers").glob("*.sh")):
        for match in _DEFINITION.finditer(script.read_text(errors="replace")):
            found.add(match.group(1) or match.group(2))
    return found


def defined(name: str, bash: set[str]) -> bool:
    return name in PYTHON_HANDLERS or name in bash
