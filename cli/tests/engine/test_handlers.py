from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from dotcli.core import changes
from dotcli.core.errors import DotError
from dotcli.engine import handlers


def test_ai_handlers_are_registered_under_their_manifest_names() -> None:
    assert {
        "install_ai_claude",
        "install_ai_grok",
        "install_ai_opencode",
        "install_ai_antigravity",
        "install_ai_topsoil",
        "generate_mcp_configs",
    } <= set(handlers.PYTHON_HANDLERS)
    assert handlers.defined("generate_mcp_configs", set())


def test_run_once_runs_a_handler_once_per_process(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    monkeypatch.setitem(handlers.PYTHON_HANDLERS, "demo", lambda: calls.append("demo"))
    monkeypatch.setattr(handlers, "_ran", set[str]())
    handlers.run_once("demo")
    handlers.run_once("demo")
    assert calls == ["demo"]


REPO = Path(__file__).resolve().parents[3]


@pytest.fixture
def bash_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "dotfiles"
    (root / "scripts" / "handlers").mkdir(parents=True)
    for name in ("handler-run.sh", "handler-lib.sh"):
        shutil.copy(REPO / "scripts" / name, root / "scripts" / name)
    (root / "scripts" / "handlers" / "demo.sh").write_text(
        "demo_ok() {\n"
        '    _info "running in $DOTFILES_DIR"\n'
        '    note_change "linked ~/.demo"\n'
        "}\n"
        "demo_fail() {\n"
        '    note_change "half done"\n'
        "    return 3\n"
        "}\n"
    )
    monkeypatch.setattr(handlers, "_ran", set[str]())
    return root


def test_bash_handlers_map_each_function_to_its_file(bash_repo: Path) -> None:
    found = handlers.bash_handlers(bash_repo)
    assert found["demo_ok"] == bash_repo / "scripts" / "handlers" / "demo.sh"
    assert handlers.bash_functions(bash_repo) == {"demo_ok", "demo_fail"}


def test_run_once_runs_a_bash_handler_and_keeps_its_changes(
    bash_repo: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    assert handlers.run_once("demo_ok", root=bash_repo)
    assert changes.RECORDER.entries == ["linked ~/.demo"]
    assert f"running in {bash_repo}" in capfd.readouterr().out
    assert handlers.run_once("demo_ok", root=bash_repo)
    assert changes.RECORDER.entries == ["linked ~/.demo"]
    assert handlers.ran("demo_ok")


def test_a_failing_bash_handler_reports_false(bash_repo: Path) -> None:
    assert not handlers.run_once("demo_fail", root=bash_repo)
    assert changes.RECORDER.entries == ["half done"]


def test_an_undefined_handler_fails(bash_repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert not handlers.run_once("nope", root=bash_repo)
    assert "nope" in capsys.readouterr().err


def test_a_python_handler_error_reports_false(
    bash_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom() -> None:
        raise DotError("broken")

    monkeypatch.setitem(handlers.PYTHON_HANDLERS, "boom", boom)
    assert not handlers.run_once("boom", root=bash_repo)


def test_an_unexpected_python_handler_error_reports_false(
    bash_repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def boom() -> None:
        raise ValueError("bad overlay")

    monkeypatch.setitem(handlers.PYTHON_HANDLERS, "boom", boom)
    assert not handlers.run_once("boom", root=bash_repo)
    err = capsys.readouterr().err
    assert "boom" in err
    assert "bad overlay" in err
