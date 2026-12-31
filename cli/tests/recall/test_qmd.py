from __future__ import annotations

import os
import signal
import time
from collections.abc import Callable
from pathlib import Path

import pytest
import yaml

from dotcli.core.errors import DotError
from dotcli.recall import qmd
from dotcli.recall.config import Source
from tests.recall.conftest import Configure

ANY = {"text": "x", "limit": 5}


@pytest.fixture
def folder(qmd_folder: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(qmd, "GRACE", 0.2)
    return qmd_folder


def indexed(configure: Configure, name: str = "widget") -> Source:
    source = configure(name)
    qmd.update(source)
    return source


def started(folder: Path) -> list[int]:
    return [int(pid) for pid in (folder / "pids").read_text().split()]


def wait_until(happened: Callable[[], bool]) -> None:
    deadline = time.monotonic() + 5
    while not happened():
        assert time.monotonic() < deadline
        time.sleep(0.02)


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
    qmd.embed(indexed(configure))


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
    widget, gadget = indexed(configure), indexed(configure, "gadget")
    (folder / "widget.json").write_text('[{"file": "tickets/w.md"}]')
    (folder / "gadget.json").write_text('[{"file": "tickets/g.md"}]')
    for _ in range(2):
        assert qmd.ask(widget, ANY)[0]["file"] == "tickets/w.md"
        assert qmd.ask(gadget, ANY)[0]["file"] == "tickets/g.md"
    assert len(started(folder)) == 2, "each server is kept for the next search"


def test_before_the_first_index_no_server_starts(configure: Configure, folder: Path) -> None:
    source = configure()
    with pytest.raises(DotError, match="not indexed yet"):
        qmd.ask(source, ANY)
    assert not (folder / "pids").exists()


def test_a_server_with_another_model_is_not_asked(
    configure: Configure, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = indexed(configure)
    qmd.ask(source, ANY)
    monkeypatch.setattr(qmd, "EMBED_MODEL", "hf:other")
    qmd.update(source)
    qmd.ask(source, ANY)
    assert len(started(folder)) == 2


def test_a_server_from_before_an_update_is_not_asked(
    configure: Configure, folder: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    script = tmp_path / "dotfiles/recall/server.mjs"
    script.parent.mkdir(parents=True)
    monkeypatch.setattr(qmd.paths, "dotfiles_dir", lambda: tmp_path / "dotfiles")
    source = indexed(configure)
    for text in ("// old", "// old", "// new"):
        script.write_text(text)
        qmd.ask(source, ANY)
    assert len(started(folder)) == 2


def test_a_server_that_died_is_replaced(configure: Configure, folder: Path) -> None:
    source = indexed(configure)
    qmd.ask(source, ANY)
    os.kill(started(folder)[0], signal.SIGKILL)
    wait_until(lambda: not qmd.answers(source))
    assert qmd.ask(source, ANY) == []
    assert len(started(folder)) == 2


def test_a_new_server_keeps_the_log_of_the_last_one(configure: Configure, folder: Path) -> None:
    source = indexed(configure)
    qmd.ask(source, ANY)
    os.kill(started(folder)[0], signal.SIGKILL)
    wait_until(lambda: not qmd.answers(source))
    qmd.ask(source, ANY)
    log = (source.data / "server.log").read_text()
    assert log.split() == [w for pid in started(folder) for w in ("serving", str(pid))]


def test_a_log_grown_large_starts_over(configure: Configure, folder: Path) -> None:
    source = indexed(configure)
    source.data.mkdir(parents=True, exist_ok=True)
    (source.data / "server.log").write_text("old\n" * 300_000)
    qmd.ask(source, ANY)
    assert (source.data / "server.log").read_text().split() == ["serving", str(started(folder)[0])]


def test_a_search_cut_off_while_the_server_starts_leaves_it_to_the_next_one(
    configure: Configure, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = indexed(configure)

    def interrupted(seconds: float) -> None:
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(qmd.time, "sleep", interrupted)
        with pytest.raises(KeyboardInterrupt):
            qmd.ask(source, ANY)
    wait_until(lambda: qmd.answers(source))
    assert qmd.ask(source, ANY) == []
    assert len(started(folder)) == 1


def test_a_server_that_exits_at_once_is_reported(configure: Configure, folder: Path) -> None:
    (folder / "server.py").write_text("raise SystemExit('no such module')")
    with pytest.raises(DotError, match="did not start"):
        qmd.ask(indexed(configure), ANY)


def test_an_index_path_from_the_shell_does_not_reach_qmd(
    configure: Configure, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("INDEX_PATH", "/tmp/shared.sqlite")
    (folder / "embed").write_text(f'echo "Done!"; printf %s "$INDEX_PATH" > "{folder}/seen"')
    qmd.embed(indexed(configure))
    assert (folder / "seen").read_text() == ""


def test_without_qmd_the_message_says_so(
    configure: Configure, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(DotError, match="not installed on this machine"):
        qmd.ask(configure(), ANY)
