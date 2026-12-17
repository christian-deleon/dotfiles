"""``dot sb secret``: the value behind a sandbox's ``command:`` secret.

sbx runs those commands from its daemon, as the user but without their environment, so
each token comes from a file: one per agents' service account
(``~/.config/op/agent-service-accounts/<account>``), each scoped to its agents' vault.
A sandbox's ``opAccount`` names which one. Never the host's own token, and never the
desktop app, whose prompt nobody would see.
"""

from __future__ import annotations

import re
from pathlib import Path

from dotcli.core import op, proc
from dotcli.core.errors import DotError

_ACCOUNT = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")


def token_file(account: str) -> Path:
    if not _ACCOUNT.fullmatch(account):
        raise DotError(f"not a service account name: '{account}'")
    return Path.home() / ".config/op/agent-service-accounts" / account


def token(account: str) -> str:
    file = token_file(account)
    try:
        found = file.read_text().strip()
    except OSError:
        found = ""
    if not found:
        raise DotError(f"no 1Password service-account token in {file}")
    return found


def read(ref: str, account: str) -> str:
    if not ref.startswith("op://"):
        raise DotError(f"not a 1Password reference (op://vault/item/field): {ref}")
    secret = token(account)
    try:
        done = proc.capture(
            ["op", "read", "--no-newline", ref], check=False, stderr=True, env={op.TOKEN: secret}
        )
    except FileNotFoundError:
        raise DotError("op is not installed") from None
    if done.returncode != 0:
        why = (done.stderr.strip().splitlines() or ["op read failed"])[-1]
        raise DotError(f"could not read {ref}: {why}")
    return done.stdout
