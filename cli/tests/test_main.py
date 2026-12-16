from __future__ import annotations

import sys

import click
import pytest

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
