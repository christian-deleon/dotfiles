from __future__ import annotations

import os
import signal
from collections.abc import Iterator
from pathlib import Path

import pytest
import yaml

from dotcli.core.errors import DotError
from dotcli.recall import qmd
from tests.engine.fakes import FakeBin
from tests.recall import fake_qmd
from tests.recall.conftest import Configure


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    monkeypatch.setattr(qmd, "GRACE", 0.2)
    yield fake_qmd.install(FakeBin(tmp_path, monkeypatch), tmp_path / "qmd")
    for source in (Path.home() / ".local/share/dotfiles/recall").glob("*/server.json"):
        os.kill(yaml.safe_load(source.read_text())["pid"], signal.SIGKILL)


def test_the_index_config_names_only_the_projects_own_folders(
    configure: Configure, folder: Path
) -> None:
    source = configure()
    qmd.update(source)
    config = yaml.safe_load((Path.home() / ".config/qmd/widget.yml").read_text())
    roots = {c["path"] for c in config["collections"].values()}
    assert roots == {str(source.corpus / kind) for kind in qmd.COLLECTIONS}
    assert all(Path(root).is_dir() for root in roots)


def test_embed_ends_a_qmd_that_finished_but_never_exits(configure: Configure, folder: Path) -> None:
    (folder / "embed").write_text('echo "Done!"; exec sleep 600')
    source = configure()
    qmd.update(source)
    qmd.embed(source)


@pytest.mark.parametrize(
    ("script", "why"),
    [
        ('echo "Another embed process is already running. Skipping."', "already"),
        ('echo "no such model"; exit 3', "no such model"),
    ],
)
def test_embed_reports_a_run_that_embedded_nothing(
    configure: Configure, folder: Path, script: str, why: str
) -> None:
    (folder / "embed").write_text(script)
    source = configure()
    qmd.update(source)
    with pytest.raises(DotError, match=why):
        qmd.embed(source)


def test_each_project_is_answered_by_its_own_server(configure: Configure, folder: Path) -> None:
    widget, gadget = configure("widget"), configure("gadget")
    (folder / "widget.json").write_text('[{"file": "qmd://tickets/w.md"}]')
    (folder / "gadget.json").write_text('[{"file": "qmd://tickets/g.md"}]')
    assert qmd.ask(widget, {})[0]["file"] == "qmd://tickets/w.md"
    assert qmd.ask(gadget, {})[0]["file"] == "qmd://tickets/g.md"
    os.kill(yaml.safe_load((widget.data / "server.json").read_text())["pid"], signal.SIGKILL)
    # A stale record that names another project's live server must not be believed.
    (widget.data / "server.json").write_text((gadget.data / "server.json").read_text())
    assert qmd.ask(widget, {})[0]["file"] == "qmd://tickets/w.md"


def test_the_server_is_reused_and_stopped_once_idle(configure: Configure, folder: Path) -> None:
    source = configure()
    qmd.ask(source, {})
    record = (source.data / "server.json").read_text()
    qmd.ask(source, {})
    assert (source.data / "server.json").read_text() == record
    qmd.stop_idle(source, 60)
    assert qmd.running(source)
    qmd.stop_idle(source, 0)
    assert not qmd.running(source)


def test_without_qmd_the_message_says_so(
    configure: Configure, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(DotError, match="not installed on this machine"):
        qmd.ask(configure(), {})
