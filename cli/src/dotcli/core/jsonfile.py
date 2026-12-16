"""JSON files written the way jq writes them, so files jq wrote before do not churn."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast


def pretty(value: object) -> str:
    """jq's default output: two-space indent, raw UTF-8, a trailing newline."""
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def compact(value: object, *, sort_keys: bool = False) -> str:
    """``jq -c`` (``jq -cS`` with ``sort_keys``), without the trailing newline."""
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False, sort_keys=sort_keys)


def load_object(path: Path, *, empty: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """The object in ``path``; None when it is missing, ``empty`` when it is blank.

    Raises ValueError when it holds anything but a JSON object.
    """
    try:
        text = path.read_text()
    except FileNotFoundError:
        return None
    if not text.strip() and empty is not None:
        return dict(empty)
    data: object = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError(f"{path} is not a JSON object")
    return cast(dict[str, Any], data)
