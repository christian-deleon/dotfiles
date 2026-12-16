"""``dot sb secret``: the value behind a sandbox's ``command:`` secret.

sbx runs those commands from its daemon, as the user but without their environment, so
the token comes from a file. It is the agents' own service account, scoped to their vault:
never the host's token, and never the desktop app, whose prompt nobody would see.
"""

from __future__ import annotations

from pathlib import Path

from dotcli.core import op, proc
from dotcli.core.errors import DotError


def token_file() -> Path:
    return Path.home() / ".config/op/agent-service-account-token"


def read(ref: str) -> str:
    if not ref.startswith("op://"):
        raise DotError(f"not a 1Password reference (op://vault/item/field): {ref}")
    file = token_file()
    try:
        token = file.read_text().strip()
    except OSError:
        token = ""
    if not token:
        raise DotError(f"no 1Password service-account token in {file}")
    try:
        done = proc.capture(
            ["op", "read", "--no-newline", ref], check=False, stderr=True, env={op.TOKEN: token}
        )
    except FileNotFoundError:
        raise DotError("op is not installed") from None
    if done.returncode != 0:
        why = (done.stderr.strip().splitlines() or ["op read failed"])[-1]
        raise DotError(f"could not read {ref}: {why}")
    return done.stdout
