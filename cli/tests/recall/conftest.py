from __future__ import annotations

import shutil
import tempfile
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest

from dotcli.recall.config import Source, load
from tests.engine.fakes import FakeBin
from tests.recall import fake_qmd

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


@pytest.fixture
def qmd_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """The folder that steers the fake QMD. The servers' sockets go somewhere short: a socket's
    path can be 107 characters, and pytest's folders are longer."""
    runtime = Path(tempfile.mkdtemp(prefix="dot-"))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(runtime))
    folder = fake_qmd.install(FakeBin(tmp_path, monkeypatch), tmp_path / "qmd")
    yield folder
    fake_qmd.stop(folder)
    shutil.rmtree(runtime)
