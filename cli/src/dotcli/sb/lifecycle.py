"""Bringing a sandbox up: what ``dot sb up`` does, and ``dot sb agent`` when a window
opens for a project whose sandbox does not exist yet."""

from __future__ import annotations

from pathlib import Path

from dotcli.core import ui
from dotcli.core.errors import USAGE, DotError
from dotcli.sb import botagent, export, netbird, sbx, service, state
from dotcli.sb.config import Config


def prepare(cfg: Config) -> Path:
    """Folders the config mounts, the export, and the sandbox's token."""
    for sub in ("hooks", "orchestrate/claims"):
        (cfg.root / ".git" / sub).mkdir(parents=True, exist_ok=True)
    out = export.refresh()
    state.ensure(cfg.name, cfg.root)
    return out


def check_bridge_and_policy() -> None:
    port = sbx.bridge_port()
    if not service.ensure_running(port):
        ui.warn(
            f"the bridge does not answer on port {port}: sandboxed agents cannot reach "
            "dot or tmux on the host (dot self install sbx sets up its service; "
            "dot sb bridge serve runs it in the foreground)"
        )
    denies, detail = sbx.policy_check()
    if not denies:
        ui.warn(f"sbx: {detail}; dot's sandboxes expect it to deny them (docs/sandbox.md)")


def agent(cfg: Config) -> Path | None:
    """The bot's ssh-agent, started again when a reboot ended it; None without a
    signing key. sbx takes whatever SSH_AUTH_SOCK it is given, so every sbx call that
    can start the sandbox gets this, never the user's own agent."""
    if cfg.signing_key is None:
        return None
    return botagent.ensure(cfg.signing_key, cfg.require_op_account())


def create(cfg: Config, out: Path, *, yes: bool) -> None:
    if not yes and not ui.interactive():
        raise DotError(f"{cfg.name} does not exist yet; dot sb up -y creates it", USAGE)
    sbx.create(cfg, out, yes=yes, agent=agent(cfg))


def up(cfg: Config, *, yes: bool) -> None:
    """Create the sandbox (asking first unless ``yes``), or start it, and give it the
    NetBird setup key it lacks."""
    out = prepare(cfg)
    check_bridge_and_policy()
    current = sbx.status(cfg.name)
    if current is None:
        create(cfg, out, yes=yes)
    elif current != "running":
        sbx.start(cfg.name, agent(cfg))
    else:
        agent(cfg)
    netbird.ensure(cfg)
