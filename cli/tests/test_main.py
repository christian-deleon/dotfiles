from __future__ import annotations

import sys
from pathlib import Path

import click
import pytest

from dotcli import main as main_module
from dotcli.core.errors import DotError, Exit
from dotcli.main import DotGroup, run


def make_root() -> click.Group:
    @click.group(cls=DotGroup, lazy={"demo": "tests.lazy_demo:group"})
    def root() -> None:
        """Root help line."""

    @root.command()
    def fail() -> None:
        """Always fails."""
        raise DotError("it broke", code=3)

    @root.command()
    def queued() -> None:
        """Prints then exits 2."""
        click.echo("queued at position 1")
        raise Exit(2)

    return root


def test_bare_root_prints_menu_and_exits_zero(capsys: pytest.CaptureFixture[str]) -> None:
    assert run(make_root(), []) == 0
    out = capsys.readouterr().out
    assert "Root help line." in out
    assert "demo" in out
    assert "fail" in out


def test_unknown_command_is_a_usage_error(capsys: pytest.CaptureFixture[str]) -> None:
    assert run(make_root(), ["nope"]) == 64
    assert "No such command" in capsys.readouterr().err


def test_bad_option_is_a_usage_error(capsys: pytest.CaptureFixture[str]) -> None:
    assert run(make_root(), ["fail", "--bogus"]) == 64


def test_dot_error_prints_prefixed_message_and_code(capsys: pytest.CaptureFixture[str]) -> None:
    assert run(make_root(), ["fail"]) == 3
    assert capsys.readouterr().err == "dot: it broke\n"


def test_exit_keeps_command_output_and_code(capsys: pytest.CaptureFixture[str]) -> None:
    assert run(make_root(), ["queued"]) == 2
    assert capsys.readouterr().out == "queued at position 1\n"


def test_bare_group_prints_its_menu(capsys: pytest.CaptureFixture[str]) -> None:
    assert run(make_root(), ["demo"]) == 0
    out = capsys.readouterr().out
    assert "Demo group." in out
    assert "hello" in out


def test_help_exits_zero(capsys: pytest.CaptureFixture[str]) -> None:
    assert run(make_root(), ["demo", "hello", "--help"]) == 0
    assert "Say hello." in capsys.readouterr().out


def test_lazy_group_is_not_imported_until_used() -> None:
    sys.modules.pop("tests.lazy_demo", None)
    assert run(make_root(), ["fail"]) == 3
    assert "tests.lazy_demo" not in sys.modules
    assert run(make_root(), ["demo", "hello"]) == 0
    assert "tests.lazy_demo" in sys.modules


def test_aliases_run_their_command_and_stay_out_of_the_menu(
    capsys: pytest.CaptureFixture[str],
) -> None:
    @click.group(cls=DotGroup, aliases={"ls": "list"})
    def root() -> None:
        """Root."""

    @root.command("list")
    def list_() -> None:
        """List things."""
        click.echo("listed")

    assert run(root, ["ls"]) == 0
    assert capsys.readouterr().out == "listed\n"
    assert run(root, []) == 0
    assert " ls " not in capsys.readouterr().out


@pytest.fixture
def execs(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> list[list[str]]:
    """Every exec main() makes, instead of making it; the checkout is tmp_path."""
    calls: list[list[str]] = []

    def execv(path: str | Path, argv: list[str]) -> None:
        calls.append([str(path), *argv[1:]])
        raise SystemExit(0)

    monkeypatch.setattr(main_module.os, "execv", execv)

    def run_locally(_root: click.Group, _argv: list[str]) -> int:
        return 0

    monkeypatch.setattr(main_module, "run", run_locally)
    monkeypatch.setenv("DOTFILES_DIR", str(tmp_path))
    return calls


def test_in_a_sandbox_the_bridge_commands_go_to_the_host(
    execs: list[list[str]], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("DOT_BRIDGE", "http://host.docker.internal:47787")
    monkeypatch.setattr(sys, "argv", ["dot", "agent", "title", "fixing it"])
    with pytest.raises(SystemExit):
        main_module.main()
    assert execs == [[str(tmp_path / "sbx/guest/dot"), "agent", "title", "fixing it"]]


def test_in_a_sandbox_other_commands_run_here(
    execs: list[list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DOT_BRIDGE", "http://host.docker.internal:47787")
    monkeypatch.setattr(sys, "argv", ["dot", "self", "doctor"])
    with pytest.raises(SystemExit) as done:
        main_module.main()
    assert done.value.code == 0
    assert execs == []


def test_without_a_bridge_nothing_is_forwarded(
    execs: list[list[str]], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("DOT_BRIDGE", raising=False)
    monkeypatch.setattr(sys, "argv", ["dot", "agent", "title", "fixing it"])
    with pytest.raises(SystemExit):
        main_module.main()
    assert execs == []
