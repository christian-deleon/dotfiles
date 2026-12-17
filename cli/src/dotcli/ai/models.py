"""Model and effort per job and harness: ``ai/models.yaml`` with the profile's ``models:``.

The merged table is written as compact JSON for agent rendering and ``dot wt new -j``.
"""

from __future__ import annotations

import json
from pathlib import Path

from dotcli.ai.target import Target
from dotcli.core import fs, ui
from dotcli.core.errors import DotError
from dotcli.engine.model import ModelEntry, Models, load_models

type Table = dict[str, dict[str, dict[str, str]]]


def file(target: Target) -> Path:
    return target.xdg("XDG_STATE_HOME", ".local/state") / "dotfiles" / "ai-models.json"


def _entry(entry: ModelEntry) -> dict[str, str]:
    out = {"model": entry.model}
    if entry.effort is not None:
        out["effort"] = entry.effort
    if entry.cli_model is not None:
        out["cli_model"] = entry.cli_model
    return out


def _merge(base: Models, profile: Models) -> Table:
    """A profile entry replaces that job's entry for that harness, nothing more."""
    table: Table = {
        job: {h: _entry(e) for h, e in entries.items()} for job, entries in base.items()
    }
    for job, entries in profile.items():
        table.setdefault(job, {}).update({h: _entry(e) for h, e in entries.items()})
    return table


def table(target: Target) -> Table | None:
    """The merged table, written to ``file()`` when it changed; None when ai/models.yaml
    is missing or malformed."""
    source = target.ai / "models.yaml"
    if not source.is_file():
        return None
    try:
        base = load_models(source)
    except DotError:
        ui.warn(
            "ai/models.yaml or the profile's models: block is malformed — every entry needs a model"
        )
        return None
    merged = _merge(base, target.profile.models if target.profile else {})
    text = json.dumps(merged, separators=(",", ":"), ensure_ascii=False)
    out = file(target)
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        current = out.read_text().rstrip("\n")
    except FileNotFoundError:
        current = None
    if current != text:
        fs.atomic_write(out, text + "\n")
    return merged
