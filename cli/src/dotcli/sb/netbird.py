"""The NetBird kit's setup key. A kit cannot carry a real secret into the sandbox, and
the key has to be there at boot, before any session, so dot puts it in a root-owned file
the kit's join script reads on every start. The kit's peers are ephemeral: once NetBird
drops one that was offline, the next start enrolls again with the same key."""

from __future__ import annotations

from dotcli.core import ui
from dotcli.core.errors import DotError
from dotcli.sb import sbx, secret
from dotcli.sb.config import Config

KEY = "/etc/netbird-sbx/setup-key"
JOIN = "/usr/local/sbin/netbird-join"
"""Both paths are the contract with sbx/kits/netbird."""


def ensure(cfg: Config) -> None:
    """Give a sandbox without the setup key its key, and join. A sandbox that has it
    joins on its own at boot, so this leaves it alone."""
    ref = cfg.netbird_setup_key
    if ref is None or sbx.guest(cfg.name, ["test", "-s", KEY]):
        return
    try:
        key = secret.read(ref, cfg.require_op_account())
    except DotError as err:
        ui.warn(f"NetBird: {err}; {cfg.name} stays off the NetBird network")
        return
    store = f"umask 077 && mkdir -p {KEY.rsplit('/', 1)[0]} && cat > {KEY}"
    if not sbx.guest(cfg.name, ["sudo", "sh", "-c", store], input=key):
        ui.warn(f"NetBird: could not store the setup key in {cfg.name}")
        return
    if not sbx.guest(cfg.name, ["sudo", JOIN]):
        ui.warn(f"NetBird: {cfg.name} did not join; see /var/log/netbird-join.log in it")
