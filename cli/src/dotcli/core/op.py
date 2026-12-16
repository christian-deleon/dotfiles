"""1Password: whether ``op`` can serve secrets here, and reading them.

Headless hosts without the desktop app use a service account. The host leaves its token
in a file; ``.commonrc`` exports it into shells, and dot reads the same file when run
outside one. A service account reads every ref directly; with the desktop app, each ref
goes to the account that holds its vault.
"""

from __future__ import annotations

import os
import subprocess
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

from dotcli.core import proc, ui

TOKEN = "OP_SERVICE_ACCOUNT_TOKEN"


@dataclass(frozen=True)
class Session:
    service: bool
    accounts: tuple[str, ...] = ()
    """Account URLs from ``op account list`` (desktop app only)."""


_UNCHECKED = object()
_session: Session | object | None = _UNCHECKED


def reset() -> None:
    global _session
    _session = _UNCHECKED


def token_file() -> Path:
    value = os.environ.get("OP_SERVICE_ACCOUNT_TOKEN_FILE")
    return Path(value) if value else Path.home() / ".config/op/service-account-token"


def _load_service_account() -> bool:
    """True when a service-account token is in the environment, from it or the file."""
    if os.environ.get(TOKEN):
        return True
    try:
        token = token_file().read_text().rstrip("\n")
    except OSError:
        return False
    if not token:
        return False
    os.environ[TOKEN] = token
    return True


def _run(args: Sequence[str], *, input: str | None = None) -> subprocess.CompletedProcess[str]:
    return proc.capture(["op", *args], check=False, input=input, stderr=True)


def _first_column(output: str) -> list[str]:
    """First field of each row after the header line."""
    rows = output.splitlines()[1:]
    return [fields[0] for row in rows if (fields := row.split())]


def session() -> Session | None:
    """How ``op`` can serve secrets, checked once per process; None (with the reason on
    stderr the first time) when it cannot."""
    global _session
    if _session is _UNCHECKED:
        _session = _check()
    return _session if isinstance(_session, Session) else None


def _check() -> Session | None:
    if proc.which("op") is None:
        ui.warn("1Password CLI not installed")
        return None
    if _load_service_account():
        if _run(["user", "get", "--me"]).returncode != 0:
            ui.warn(f"1Password rejected the service account token in {token_file()}")
            return None
        return Session(service=True)
    listed = _run(["account", "list"])
    if listed.returncode != 0:
        ui.warn("1Password CLI cannot connect to the desktop app")
        if "cannot connect to 1Password app" in listed.stdout + listed.stderr:
            ui.info(
                "Fix: 1Password app > Settings > Developer > Enable 'Connect with 1Password CLI'"
            )
        return None
    accounts = [url for url in _first_column(listed.stdout) if url != "URL"]
    if not accounts:
        ui.warn("no 1Password account is added to the CLI (op account add)")
        return None
    return Session(service=False, accounts=tuple(accounts))


def _account_args(account: str | None) -> list[str]:
    return ["--account", account] if account else []


def read(ref: str, account: str | None = None) -> str | None:
    """One secret, without trailing newlines; None when op cannot read it."""
    result = proc.capture(["op", "read", ref, *_account_args(account)], check=False, stderr=True)
    return result.stdout.rstrip("\n") if result.returncode == 0 else None


def inject(refs: Sequence[str], account: str | None = None) -> list[str] | None:
    """Every ref through one ``op inject``, so the desktop app prompts once.

    None when it fails or comes back with a different number of lines (a multi-line
    secret); read those one by one instead.
    """
    template = "".join(f"{{{{ {ref} }}}}\n" for ref in refs)
    result = _run(["inject", *_account_args(account)], input=template)
    if result.returncode != 0:
        return None
    lines = result.stdout.rstrip("\n").split("\n")
    return lines if len(lines) == len(refs) else None


def _vault_accounts(accounts: Sequence[str]) -> dict[str, str]:
    owners: dict[str, str] = {}
    for account in accounts:
        listed = proc.capture(
            ["op", "vault", "list", "--account", account], check=False, stderr=True
        )
        for vault in _first_column(listed.stdout):
            if vault != "ID":
                owners.setdefault(vault, account)
    return owners


def resolve(refs: Iterable[str]) -> tuple[dict[str, str], bool]:
    """Secrets for ``op://`` refs, across every account the desktop app knows.

    Returns what could be read and whether every ref was.
    """
    wanted = sorted(set(refs))
    if not wanted:
        return {}, True
    found = session()
    if found is None:
        return {}, False

    ok = True
    by_account: dict[str, list[str]] = {}
    owners = {} if found.service else _vault_accounts(found.accounts)
    for ref in wanted:
        if found.service:
            by_account.setdefault("", []).append(ref)
            continue
        vault = ref.split("/")[2]
        if vault not in owners:
            ui.warn(f"Vault {vault} not found in any account")
            ok = False
            continue
        by_account.setdefault(owners[vault], []).append(ref)

    secrets: dict[str, str] = {}
    for account in sorted(by_account):
        batch = by_account[account]
        values = inject(batch, account or None)
        if values is not None:
            secrets.update(zip(batch, values, strict=True))
            continue
        for ref in batch:
            secret = read(ref, account or None)
            if secret is None:
                ui.warn(f"Failed to read {ref}")
                ok = False
                continue
            secrets[ref] = secret
    return secrets, ok
