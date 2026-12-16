from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest

from dotcli.core import op
from tests.conftest import system_path

FAKE_OP = r"""#!/bin/bash
printf '%s\n' "$*" >> "$OP_LOG"
case "$1 $2" in
    "account list")
        [ -n "$OP_NO_APP" ] && { echo "[ERROR] cannot connect to 1Password app" >&2; exit 1; }
        [ -n "$OP_NO_ACCOUNTS" ] && { echo "No accounts configured." >&2; exit 0; }
        printf 'URL                  EMAIL      USER ID\n'
        printf 'my.1password.com     me@x.com   U1\n'
        printf 'work.1password.com   me@w.com   U2\n'
        ;;
    "vault list")
        echo "ID    NAME"
        case "$4" in
            my.1password.com) echo "vp    Personal" ;;
            work.1password.com) echo "vw    Work" ;;
        esac
        ;;
    "user get") [ "$OP_SERVICE_ACCOUNT_TOKEN" = good ] ;;
    "inject "* | "inject")
        [ -n "$OP_INJECT_FAILS" ] && exit 1
        while IFS= read -r line; do
            ref="${line#'{{ '}"
            ref="${ref%' }}'}"
            case "$ref" in
                */multi) printf 'line1\nline2\n' ;;
                *) printf 'secret:%s\n' "${ref#op://}" ;;
            esac
        done
        ;;
    "read "*)
        case "$2" in
            */missing) exit 1 ;;
            */multi) printf 'line1\nline2\n' ;;
            *) printf 'read:%s\n' "${2#op://}" ;;
        esac
        ;;
esac
"""


@pytest.fixture
def fake_op(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    script = bin_dir / "op"
    script.write_text(FAKE_OP)
    script.chmod(0o755)
    log = tmp_path / "op.log"
    log.touch()
    monkeypatch.setenv("PATH", system_path(bin_dir))
    monkeypatch.setenv("OP_LOG", str(log))
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("OP_SERVICE_ACCOUNT_TOKEN", raising=False)
    monkeypatch.delenv("OP_SERVICE_ACCOUNT_TOKEN_FILE", raising=False)
    op.reset()
    yield log
    op.reset()


def calls(log: Path) -> list[str]:
    return log.read_text().splitlines()


def test_not_installed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    op.reset()
    assert op.session() is None


def test_desktop_app_unreachable(fake_op: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OP_NO_APP", "1")
    assert op.session() is None
    assert op.session() is None
    assert calls(fake_op) == ["account list"]


def test_no_accounts_is_no_session(
    fake_op: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("OP_NO_ACCOUNTS", "1")
    assert op.session() is None
    assert "no 1Password account" in capsys.readouterr().err


def test_service_account_from_the_token_file(fake_op: Path, tmp_path: Path) -> None:
    token = tmp_path / ".config" / "op" / "service-account-token"
    token.parent.mkdir(parents=True)
    token.write_text("good")
    found = op.session()
    assert found is not None and found.service
    assert os.environ["OP_SERVICE_ACCOUNT_TOKEN"] == "good"
    secrets, ok = op.resolve(["op://v1/item/a", "op://v2/item/b"])
    assert ok
    assert secrets == {"op://v1/item/a": "secret:v1/item/a", "op://v2/item/b": "secret:v2/item/b"}
    assert calls(fake_op) == ["user get --me", "inject"]


@pytest.mark.parametrize(("content", "token"), [("good\n", "good"), ("\n\n", None)])
def test_token_file_trailing_newlines_are_dropped(
    fake_op: Path, tmp_path: Path, content: str, token: str | None
) -> None:
    path = tmp_path / ".config" / "op" / "service-account-token"
    path.parent.mkdir(parents=True)
    path.write_text(content)
    found = op.session()
    assert os.environ.get("OP_SERVICE_ACCOUNT_TOKEN") == token
    assert found is not None and found.service == (token is not None)


def test_rejected_service_token(fake_op: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OP_SERVICE_ACCOUNT_TOKEN", "bad")
    assert op.session() is None


def test_desktop_app_injects_once_per_account(fake_op: Path) -> None:
    secrets, ok = op.resolve(["op://vw/i/f", "op://vp/i/f", "op://vp/j/g", "op://vp/i/f"])
    assert ok
    assert secrets == {
        "op://vp/i/f": "secret:vp/i/f",
        "op://vp/j/g": "secret:vp/j/g",
        "op://vw/i/f": "secret:vw/i/f",
    }
    injects = [c for c in calls(fake_op) if c.startswith("inject")]
    assert injects == ["inject --account my.1password.com", "inject --account work.1password.com"]


def test_unknown_vault_fails_but_resolves_the_rest(fake_op: Path) -> None:
    secrets, ok = op.resolve(["op://nowhere/i/f", "op://vp/i/f"])
    assert not ok
    assert secrets == {"op://vp/i/f": "secret:vp/i/f"}


def test_misaligned_batch_falls_back_to_reads(fake_op: Path) -> None:
    secrets, ok = op.resolve(["op://vp/i/multi", "op://vp/i/f", "op://vp/i/missing"])
    assert not ok
    assert secrets == {"op://vp/i/multi": "line1\nline2", "op://vp/i/f": "read:vp/i/f"}


def test_read_strips_trailing_newlines(fake_op: Path) -> None:
    assert op.read("op://vp/i/f") == "read:vp/i/f"
    assert op.read("op://vp/i/missing") is None


def test_no_refs_needs_no_op(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    op.reset()
    assert op.resolve([]) == ({}, True)
