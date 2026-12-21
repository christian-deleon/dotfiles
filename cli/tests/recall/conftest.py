from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from dotcli.recall.config import Source, load

type Configure = Callable[..., Source]


@pytest.fixture
def configure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Configure:
    """Write a project's recall.yaml into a scratch agent-files and load it."""
    overlays = tmp_path / "agent-files"
    monkeypatch.setenv("DOT_AGENT_FILES", str(overlays))

    def write(name: str = "widget", text: str | None = None) -> Source:
        home = overlays / "projects" / name
        home.mkdir(parents=True, exist_ok=True)
        checkout = Path.home() / "code" / name
        checkout.mkdir(parents=True, exist_ok=True)
        (home / "recall.yaml").write_text(
            text or f"checkout: ~/code/{name}\nrepos: [acme/{name}, acme/{name}-db]\n"
        )
        return load(name)

    return write
