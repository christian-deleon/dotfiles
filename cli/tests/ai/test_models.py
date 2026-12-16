from __future__ import annotations

import json
from pathlib import Path

import pytest

from dotcli.ai import models
from tests.ai.conftest import MakeTarget, write

PROFILE = """\
name: custom
items: [claude]
models:
  plan:
    claude: {model: fable}
  extra:
    grok: {model: grok-x, effort: low}
"""


def test_profile_entries_replace_single_job_harness_pairs(
    home: Path, make_target: MakeTarget
) -> None:
    target = make_target(profile_text=PROFILE)
    table = models.table(target)
    assert table is not None
    assert table["plan"]["claude"] == {"model": "fable"}
    assert table["plan"]["grok"] == {"model": "grok-4.7", "effort": "xhigh"}
    assert table["extra"] == {"grok": {"model": "grok-x", "effort": "low"}}
    written = (home / ".local/state/dotfiles/ai-models.json").read_text()
    assert written == json.dumps(table, separators=(",", ":"), ensure_ascii=False) + "\n"
    assert written.startswith('{"plan":{"claude":{"model":"fable"},"grok":{"model":"grok-4.7"')
    assert list(table) == ["plan", "small", "extra"]


def test_unchanged_table_is_not_rewritten(home: Path, make_target: MakeTarget) -> None:
    target = make_target()
    models.table(target)
    file = home / ".local/state/dotfiles/ai-models.json"
    file.write_text(file.read_text().rstrip("\n") + "\n\n")
    models.table(target)
    assert file.read_text().endswith("}\n\n")


def test_malformed_models_yield_none(
    root: Path, make_target: MakeTarget, capsys: pytest.CaptureFixture[str]
) -> None:
    write(root / "ai" / "models.yaml", "plan:\n  claude: {effort: high}\n")
    assert models.table(make_target()) is None
    assert "malformed" in capsys.readouterr().err


def test_missing_models_yield_none(root: Path, make_target: MakeTarget) -> None:
    (root / "ai" / "models.yaml").unlink()
    assert models.table(make_target()) is None
