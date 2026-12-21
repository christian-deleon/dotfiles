from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest
import yaml

from dotcli.core import ui
from dotcli.main import cli, run
from dotcli.recall import config, export, picker, qmd
from dotcli.recall.config import Source
from tests.conftest import system_path
from tests.git_fixtures import git, make_clone, write_gitconfig
from tests.recall.conftest import Configure

pytestmark = pytest.mark.usefixtures("qmd_folder")


def index(folder: Path, source: Source, secret: str) -> None:
    """Give a project one conversation, one ticket and an index that returns them."""
    qmd.update(source)
    meta = {"kind": "conversation", "date": "2026-02-01", "harness": "claude"}
    path = source.corpus / "talks/claude-x/000.md"
    path.parent.mkdir(parents=True)
    path.write_text(f"---\n---\n# chat\n\n**You:** {secret}\n")
    hit = {"file": "talks/claude-x/000.md", "title": "chat", "line": 5, "metadata": meta}
    snippet = f"@@ -4,2 @@ (3 before, 0 after)\n4: \n5: **You:** {secret}"
    (folder / f"{source.name}.json").write_text(json.dumps([{**hit, "snippet": snippet}]))
    ticket: dict[str, Any] = {
        "title": f"{secret} ticket",
        "kind": "issue",
        "state": "open",
        "date": "2026-01-01",
        "created": "2026-01-01T00:00:00Z",
        "milestone": None,
        "path": "tickets/0001/000.md",
        "closes": [],
        "needs": [],
        "mentions": [],
    }
    source.links.write_text(json.dumps({"tickets": {f"{source.name}#1": ticket}, "entries": {}}))
    body = source.corpus / "tickets/0001/000.md"
    body.parent.mkdir(parents=True)
    body.write_text(f"---\n---\n# t\n\n{secret}\n")


def test_two_projects_never_see_each_others_results(
    configure: Configure,
    qmd_folder: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    widget, gadget = configure("widget"), configure("gadget")
    index(qmd_folder, widget, "alpha")
    index(qmd_folder, gadget, "omega")
    for source, own, other in ((widget, "alpha", "omega"), (gadget, "omega", "alpha")):
        monkeypatch.chdir(source.checkout)
        for args in (["search", "anything"], ["issue", "1"], ["search", "--json", "anything"]):
            assert run(cli, ["recall", *args]) == 0
            out = capsys.readouterr().out
            assert own in out
            assert other not in out
    assert run(cli, ["recall", "issue", "widget#1"]) == 1


def test_outside_every_project_nothing_is_searched(
    configure: Configure,
    qmd_folder: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    index(qmd_folder, configure(), "alpha")
    monkeypatch.chdir(Path.home())
    assert run(cli, ["recall", "search", "anything"]) == 1
    said = capsys.readouterr()
    assert "covers no project" in said.err
    assert not said.out
    assert run(cli, ["recall", "search", "-p", "widget", "anything"]) == 0
    assert "alpha" in capsys.readouterr().out


def test_a_result_shows_when_who_and_where(
    configure: Configure,
    qmd_folder: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = configure()
    index(qmd_folder, source, "alpha")
    monkeypatch.chdir(source.checkout)
    run(cli, ["recall", "search", "any", "thing"])
    out = capsys.readouterr().out
    assert "2026-02-01 · conversation · you said · claude" in out
    assert "**You:** alpha" in out
    assert "@@" not in out
    assert f"{source.corpus}/talks/claude-x/000.md:5" in out


def test_options_become_filters(
    configure: Configure, qmd_folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = configure()
    qmd.update(source)
    monkeypatch.chdir(source.checkout)
    run(cli, ["recall", "search", "--mine", "--since", "2026-01-01", "q"])
    asked = json.loads((qmd_folder / "asked").read_text())
    assert asked["collections"] == ["talks"]
    fields = [r["field"] for r in asked["filter"]["operands"]]
    assert fields == ["by", "date"]
    assert run(cli, ["recall", "search", "--since", "last week", "q"]) == 64


def test_init_writes_the_private_file_from_the_checkouts_origin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    write_gitconfig(Path.home())
    overlays = tmp_path / "overlays"
    git("init", "-q", overlays)
    monkeypatch.setenv("DOT_AGENT_FILES", str(overlays))
    clone = make_clone(Path.home(), "widget")
    git("remote", "set-url", "origin", "git@git.example.com:acme/widget.git", cwd=clone)
    monkeypatch.chdir(clone)
    assert run(cli, ["recall", "init"]) == 0
    written = yaml.safe_load(config.file_of("widget").read_text())
    assert written == {"checkout": "~/widget", "repos": ["acme/widget"]}
    assert config.here(None, clone / "src").name == "widget"
    assert git("status", "--porcelain", cwd=overlays) == ""
    assert run(cli, ["recall", "init"]) == 1
    assert "already" in capsys.readouterr().err


def test_status_lists_each_project(
    configure: Configure, qmd_folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    index(qmd_folder, configure(), "alpha")
    assert run(cli, ["recall", "status"]) == 0
    out = capsys.readouterr().out
    assert "widget" in out
    assert "never" in out
    assert "1 talks" in out


def test_where_names_recall_only_where_it_can_answer(
    configure: Configure,
    qmd_folder: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def where() -> str:
        assert run(cli, ["project", "where"]) == 0
        return capsys.readouterr().out

    write_gitconfig(Path.home())
    source = configure()
    git("init", "-q", source.checkout)
    monkeypatch.chdir(source.checkout)
    assert "ecall" not in where(), "configured, but nothing is indexed yet"
    index(qmd_folder, source, "alpha")
    assert "Recall is on" in where()
    with monkeypatch.context() as patch:
        patch.setenv("PATH", system_path())
        assert "ecall" not in where(), "indexed elsewhere, but QMD is not installed here"
    other = Path.home() / "code/other"
    git("init", "-q", other)
    monkeypatch.chdir(other)
    assert "ecall" not in where()


def test_one_projects_failure_does_not_stop_the_others_refresh(
    configure: Configure, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    configure("gadget")
    configure("widget")
    tried: list[str] = []

    def refresh(source: Source) -> export.Done:
        tried.append(source.name)
        if source.name == "gadget":
            raise ValueError("details.json is cut short")
        return export.Done(0, 0, 0, 0)

    monkeypatch.setattr(export, "refresh", refresh)
    assert run(cli, ["recall", "refresh", "--all"]) == 1
    assert tried == ["gadget", "widget"]
    assert "gadget: details.json is cut short" in capsys.readouterr().err


def test_a_full_list_says_how_to_see_more(
    configure: Configure,
    qmd_folder: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = configure()
    index(qmd_folder, source, "alpha")
    monkeypatch.chdir(source.checkout)
    assert run(cli, ["recall", "search", "-n", "1", "x"]) == 0
    assert "-n 5" in capsys.readouterr().out
    assert run(cli, ["recall", "search", "-n", "2", "x"]) == 0
    assert "-n" not in capsys.readouterr().out


def test_the_pickers_rows_carry_the_place_and_one_line_to_filter(
    configure: Configure,
    qmd_folder: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    source = configure()
    index(qmd_folder, source, "alpha")
    monkeypatch.chdir(source.checkout)
    assert run(cli, ["recall", "search", "--rows", "--", "x"]) == 0
    [row] = capsys.readouterr().out.splitlines()
    path, line, shown = re.sub(r"\x1b\[\d*m", "", row).split("\t")
    assert path == str(source.corpus / "talks/claude-x/000.md")
    assert line == "5"
    assert shown.split() == ["2026-02-01", "conversation", "claude", "chat", "**You:**", "alpha"]
    assert run(cli, ["recall", "search", "--rows", "--", ""]) == 0
    assert capsys.readouterr().out == ""


def test_without_a_question_a_terminal_gets_the_picker(
    configure: Configure, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = configure()
    monkeypatch.chdir(source.checkout)
    monkeypatch.setattr(ui, "interactive", lambda: True)
    opened: list[tuple[str, list[str]]] = []
    monkeypatch.setattr(picker, "browse", lambda s, options: opened.append((s.name, options)))  # type: ignore[misc]
    assert run(cli, ["recall"]) == 0
    assert run(cli, ["recall", "search", "-c", "talks", "--mine", "--since", "2026-01-01"]) == 0
    assert opened == [
        ("widget", ["-n", "200"]),
        ("widget", ["-n", "200", "-c", "talks", "--mine", "--since", "2026-01-01"]),
    ]


def test_without_a_terminal_the_bare_command_is_its_menu(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert run(cli, ["recall"]) == 0
    assert "refresh" in capsys.readouterr().out
    assert run(cli, ["recall", "search"]) == 64
