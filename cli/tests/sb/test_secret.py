"""dot sb secret: one 1Password read with the agents' service-account token, never a prompt."""

from __future__ import annotations

from pathlib import Path

import pytest

from dotcli.core.errors import DotError
from dotcli.main import cli, run
from dotcli.sb import secret
from tests.conftest import system_path


@pytest.fixture
def fake_op(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An ``op`` that prints the token it was given and the ref, or fails for refs
    containing ``missing``."""
    folder = tmp_path / "op-bin"
    folder.mkdir()
    script = folder / "op"
    script.write_text(
        "#!/bin/sh\n"
        'case "$*" in *missing*) echo "[ERROR] item not found" >&2; exit 1;; esac\n'
        'printf "%s|%s" "$OP_SERVICE_ACCOUNT_TOKEN" "$*"\n'
    )
    script.chmod(0o755)
    monkeypatch.setenv("PATH", system_path(folder))
    return folder


@pytest.fixture
def token() -> Path:
    file = Path.home() / ".config/op/agent-service-account-token"
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text("ops_tok\n")
    return file


def test_reads_with_the_token_file(fake_op: Path, token: Path) -> None:
    assert secret.read("op://Agents/x/credential") == (
        "ops_tok|read --no-newline op://Agents/x/credential"
    )


def test_without_a_token_file_it_fails_rather_than_prompt(
    fake_op: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OP_SERVICE_ACCOUNT_TOKEN", "from-the-shell")
    with pytest.raises(DotError, match="agent-service-account-token"):
        secret.read("op://Agents/x/credential")


def test_never_uses_the_hosts_own_service_account(
    fake_op: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    host = tmp_path / "host-token"
    host.write_text("host_tok\n")
    monkeypatch.setenv("OP_SERVICE_ACCOUNT_TOKEN_FILE", str(host))
    (Path.home() / ".config/op").mkdir(parents=True)
    (Path.home() / ".config/op/service-account-token").write_text("host_tok\n")
    with pytest.raises(DotError, match="agent-service-account-token"):
        secret.read("op://Agents/x/credential")


def test_a_failed_read_names_the_ref(fake_op: Path, token: Path) -> None:
    with pytest.raises(DotError, match=r"op://Agents/missing/credential.*item not found"):
        secret.read("op://Agents/missing/credential")


def test_only_op_refs(token: Path) -> None:
    with pytest.raises(DotError, match="op://"):
        secret.read("Agents/x")


def test_the_command_prints_the_value_alone(
    fake_op: Path, token: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(cli, ["sb", "secret", "op://Agents/x/credential"]) == 0
    assert capsys.readouterr().out == "ops_tok|read --no-newline op://Agents/x/credential"
