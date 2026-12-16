"""Where ``config.handler`` and ``post_install`` names are implemented.

A name in PYTHON_HANDLERS runs in-process; any other must be a function defined in
scripts/handlers/*.sh.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path

PYTHON_HANDLERS: dict[str, Callable[[], object]] = {}

_DEFINITION = re.compile(
    r"^(?:function\s+([A-Za-z_][A-Za-z0-9_]*)|([A-Za-z_][A-Za-z0-9_]*)\s*\(\))", re.MULTILINE
)


def bash_functions(root: Path) -> set[str]:
    """Functions defined at the start of a line in scripts/handlers/*.sh."""
    found: set[str] = set()
    for script in sorted((root / "scripts" / "handlers").glob("*.sh")):
        for match in _DEFINITION.finditer(script.read_text(errors="replace")):
            found.add(match.group(1) or match.group(2))
    return found


def defined(name: str, bash: set[str]) -> bool:
    return name in PYTHON_HANDLERS or name in bash
