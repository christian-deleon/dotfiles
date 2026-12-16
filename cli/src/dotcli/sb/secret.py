"""``dot sb secret``: the value behind a sandbox's ``command:`` secret.

sbx runs those commands from its daemon, as the user but without their environment, so
the service-account token comes from its file. There is no fallback to the desktop app:
an unattended read must fail, not wait on a prompt nobody sees.
"""

from __future__ import annotations

from dotcli.core import op, proc
from dotcli.core.errors import DotError


def read(ref: str) -> str:
    if not ref.startswith("op://"):
        raise DotError(f"not a 1Password reference (op://vault/item/field): {ref}")
    file = op.token_file()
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
