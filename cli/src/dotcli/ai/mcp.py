"""MCP servers for every enabled harness, from one roster.

The roster is ``ai/mcp-servers.json.tpl`` (launch fields, ``op://`` refs). A linked env
may add ``agent-files/env/<name>/mcp.json``, merged onto the roster first (env and
headers maps merge key by key) so work-only hosts and credential commands stay out of
this repo. The profile's ``mcp.enable`` picks the servers (else the roster's
``default: true`` ones) and ``mcp.override`` patches their launch fields. Each harness
gets exactly that set: hand toggles are reset on the next run. Secrets are read only
for the enabled servers.

A run is skipped when the inputs hash the same as last time and every harness still has
the names it was last given (``~/.cache/dotfiles/<harness>-mcp-servers``).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any, cast

from dotcli.ai import env, grok, grok_toml, opencode
from dotcli.ai.target import Target
from dotcli.core import fs, jsonfile, op, proc, ui
from dotcli.engine.model import MCP_OVERRIDE_FIELDS, Profile

type Json = dict[str, Any]

_REMOTE = ("http", "sse", "streamable-http", "remote")
_REF = re.compile(r'op://[^"]+')


def _truthy(value: object) -> bool:
    """jq truthiness: only null and false are false."""
    return value is not None and value is not False


def _profile_mcp(profile: Profile | None) -> Json:
    """The profile's ``mcp:`` block as it reads in YAML."""
    if profile is None or profile.mcp is None:
        return {}
    block: Json = {}
    if profile.mcp.enable is not None:
        block["enable"] = list(profile.mcp.enable)
    if profile.mcp.override:
        block["override"] = profile.mcp.override
    return block


def _pick(server: Json) -> Json:
    return {k: v for k, v in server.items() if k in MCP_OVERRIDE_FIELDS}


def merge_env_overlay(roster: Json, overlay: Json) -> Json:
    """The overlay wins per launch field; env and headers merge key by key. Servers the
    roster does not define are ignored. ValueError when a server's entry is not an
    object."""
    merged = dict(roster)
    for name, value in overlay.items():
        if name not in merged:
            continue
        if not isinstance(value, dict):
            raise ValueError(f"Env MCP overlay entry is not a JSON object: {name}")
        over = _pick(cast(Json, value))
        base = cast(Json, merged[name])
        server = {**base, **{k: v for k, v in over.items() if k not in ("env", "headers")}}
        server["env"] = {**(base.get("env") or {}), **(over.get("env") or {})}
        server["headers"] = {**(base.get("headers") or {}), **(over.get("headers") or {})}
        for key in ("env", "headers"):
            if not server[key]:
                del server[key]
        merged[name] = server
    return merged


def _enabled(roster: Json, profile_mcp: Json) -> set[str]:
    if "enable" in profile_mcp:
        return {n for n in profile_mcp["enable"] if isinstance(n, str) and n in roster}
    return {
        n for n, s in roster.items() if isinstance(s, dict) and cast(Json, s).get("default") is True
    }


def _strings(value: object, change: Callable[[str], str]) -> object:
    """``value`` with ``change`` applied to every string in it (not to keys)."""
    if isinstance(value, str):
        return change(value)
    if isinstance(value, dict):
        return {k: _strings(v, change) for k, v in cast(Json, value).items()}
    if isinstance(value, list):
        return [_strings(v, change) for v in cast(list[object], value)]
    return value


def select(roster: Json, enabled: set[str], profile_mcp: Json, home: Path) -> Json:
    """The enabled servers with the profile's overrides and ``$HOME`` expanded.

    Overrides apply before secrets are resolved, so their ``op://`` values resolve too. A
    command override without args drops the roster's args. Shell-style ``$HOME`` (JSON
    has none) is expanded here, before injection, so a secret's own text is never edited.
    """
    overrides = cast(Json, profile_mcp.get("override") or {})
    selected: Json = {}
    for name, server in roster.items():
        if name not in enabled:
            continue
        value = dict(cast(Json, server))
        over = overrides.get(name)
        if _truthy(over):
            over = cast(Json, over)
            if "command" in over and "args" not in over:
                value.pop("args", None)
            value = {**value, **_pick(over)}
        selected[name] = value
    return cast(Json, _strings(selected, lambda s: s.replace("$HOME", str(home))))


def _refs(value: object) -> Iterator[str]:
    if isinstance(value, str):
        yield from _REF.findall(value)
    elif isinstance(value, dict):
        for v in cast(Json, value).values():
            yield from _refs(v)
    elif isinstance(value, list):
        for v in cast(list[object], value):
            yield from _refs(v)


def _drop_secret_servers(selected: Json) -> Json:
    needs = [n for n, s in selected.items() if "op://" in jsonfile.compact(s)]
    if needs:
        ui.warn(f"Skipping MCP servers that need 1Password: {', '.join(needs)}")
    return {n: s for n, s in selected.items() if n not in needs}


def resolve_secrets(selected: Json) -> Json:
    """Every ``op://`` ref replaced by its secret; when 1Password cannot serve them all,
    the servers that need one are left out instead."""
    refs = set(_refs(selected))
    if not refs:
        return selected
    if not proc.which("op"):
        ui.warn("1Password CLI not installed — MCP servers needing secrets will be skipped")
        return _drop_secret_servers(selected)
    ui.info("Injecting MCP secrets via 1Password...")
    secrets, ok = op.resolve(refs)
    if not ok:
        ui.warn("1Password injection failed — falling back to keyless servers only")
        return _drop_secret_servers(selected)
    subs = sorted(secrets.items(), key=lambda kv: -len(kv[0]))

    def substitute(text: str) -> str:
        for ref, secret in subs:
            text = text.replace(ref, secret)
        return text

    return cast(Json, _strings(selected, substitute))


# ─── Writers ──────────────────────────────────────────────────────────────────


def _record(written: Path, resolved: Json) -> None:
    written.write_text("".join(f"{name}\n" for name in sorted(resolved)))


def _previous(written: Path) -> list[str]:
    try:
        return written.read_text().splitlines()
    except FileNotFoundError:
        return []


def _managed(servers: Json, managed: set[str], new: Json) -> Json:
    """Servers added by hand stay; every managed name is dropped unless enabled."""
    return {**{k: v for k, v in servers.items() if k not in managed}, **new}


def _claude_server(spec: Json) -> Json:
    kind = spec.get("type") or ("http" if _truthy(spec.get("url")) else "stdio")
    if kind in _REMOTE:
        out: Json = {"type": "sse" if kind == "sse" else "http", "url": spec.get("url")}
        if _truthy(spec.get("headers")):
            out["headers"] = spec["headers"]
        return out
    out = {"type": "stdio", "command": spec.get("command")}
    for key in ("args", "env"):
        if _truthy(spec.get(key)):
            out[key] = spec[key]
    return out


def write_claude(target: Target, resolved: Json, written: Path, roster: set[str]) -> bool:
    """Merge into ~/.claude.json ``mcpServers``.

    Running Claude sessions rewrite that file (OAuth, project state), so a no-op write is
    skipped, and the merge gives up if the file changed meanwhile rather than clobber it.
    """
    cfg = target.home / ".claude.json"
    before = None
    current: Json = {}
    if cfg.exists():
        raw = cfg.read_bytes()
        before = hashlib.sha256(raw).digest()
        try:
            data: object = json.loads(raw)
        except ValueError:
            data = None
        if not isinstance(data, dict):
            ui.warn("Could not parse ~/.claude.json — leaving Claude MCP unchanged")
            return False
        current = cast(Json, data)
    managed = roster | set(_previous(written))
    servers = _managed(
        cast(Json, current.get("mcpServers") or {}),
        managed,
        {n: _claude_server(cast(Json, s)) for n, s in resolved.items()},
    )
    if not (cfg.exists() and current.get("mcpServers") == servers):
        if before is not None and hashlib.sha256(cfg.read_bytes()).digest() != before:
            ui.warn("Claude rewrote ~/.claude.json during the merge — rerun 'dot ai mcp'")
            return False
        fs.atomic_write(cfg, jsonfile.pretty({**current, "mcpServers": servers}), mode=0o600)
        target.changes.note("updated Claude MCP servers")
        ui.info("Updated Claude MCP servers in ~/.claude.json")
    _record(written, resolved)
    return True


def write_grok(target: Target, resolved: Json, written: Path, roster: set[str]) -> bool:
    cfg = grok.config_path(target)
    try:
        cfg.parent.mkdir(parents=True, exist_ok=True)
        raw = cfg.read_bytes() if cfg.exists() else b""
        text = grok_toml.merge_config(
            raw.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n"), resolved, set(resolved)
        )
        changed = grok.write_config(cfg, raw, text)
    except OSError, UnicodeDecodeError, TypeError:
        ui.warn("Failed to merge Grok Build CLI MCP servers into ~/.grok/config.toml")
        return False
    _record(written, resolved)
    if changed:
        target.changes.note("updated Grok Build CLI MCP servers")
        ui.info("Updated Grok Build CLI MCP servers in ~/.grok/config.toml")
    return _write_grok_desktop(target, resolved, written, roster)


def _desktop_record(written: Path) -> Path:
    return written.with_name("grok-desktop-mcp-servers")


def _write_grok_desktop(target: Target, resolved: Json, written: Path, roster: set[str]) -> bool:
    """The Grok Build desktop app (not the CLI, which is also called Grok Build) runs
    Cursor's agent host, which reads ``~/.cursor/mcp.json`` and not ``~/.grok/config.toml``.
    The app creates ``~/.cursor``, so a machine without it has no desktop app to feed."""
    cursor = target.home / ".cursor"
    if not cursor.is_dir():
        return True
    return _write_mcp_servers_json(
        target,
        cursor / "mcp.json",
        "Grok Build desktop app",
        resolved,
        _desktop_record(written),
        roster,
    )


def _opencode_server(spec: Json) -> Json:
    if spec.get("type") in _REMOTE:
        out: Json = {"type": "remote", "url": spec.get("url")}
        if _truthy(spec.get("headers")):
            out |= {"headers": spec["headers"], "oauth": False}
        if "oauth" in spec:
            out["oauth"] = spec["oauth"]
        return out
    out = {"type": "local", "command": [spec.get("command"), *(spec.get("args") or [])]}
    if _truthy(spec.get("env")):
        out["environment"] = spec["env"]
    return out


def write_opencode(target: Target, resolved: Json, written: Path, roster: set[str]) -> bool:
    cfg = opencode.config_dir(target) / "opencode.json"
    template = cfg.with_name("opencode.json.tpl")
    if not cfg.exists() and template.is_file():
        cfg.write_bytes(template.read_bytes())
    try:
        current = jsonfile.load_object(cfg)
    except ValueError:
        current = None
    if current is None:
        ui.warn("Could not parse opencode.json — leaving OpenCode MCP unchanged")
        return False
    servers = {n: _opencode_server(cast(Json, s)) for n, s in resolved.items()}
    rest = {k: v for k, v in current.items() if k != "mcp"}
    text = jsonfile.pretty(opencode.deep_merge(rest, {"mcp": {"servers": servers}}))
    _record(written, resolved)
    if cfg.read_text() == text:
        return True
    fs.atomic_write(cfg, text, mode=0o600)
    target.changes.note("updated OpenCode MCP servers")
    opencode.mark_changed(target)
    ui.info("Updated OpenCode MCP servers in opencode.json")
    return True


def _plain_server(spec: Json) -> Json:
    """The ``mcpServers`` shape Antigravity and Cursor share."""
    if _truthy(spec.get("url")):
        out: Json = {"url": spec["url"]}
        if _truthy(spec.get("headers")):
            out["headers"] = spec["headers"]
        return out
    out = {"command": spec.get("command")}
    for key in ("args", "env"):
        if _truthy(spec.get(key)):
            out[key] = spec[key]
    return out


def _write_mcp_servers_json(
    target: Target, cfg: Path, label: str, resolved: Json, written: Path, roster: set[str]
) -> bool:
    """Merge like Claude's; the file may be empty (agy creates it so), which counts as {}."""
    try:
        current = jsonfile.load_object(cfg, empty={})
    except ValueError:
        ui.warn(f"Could not parse {_home_path(target, cfg)} — leaving {label} MCP unchanged")
        return False
    present = current is not None and cfg.stat().st_size > 0
    current = current or {}
    managed = roster | set(_previous(written))
    servers = _managed(
        cast(Json, current.get("mcpServers") or {}),
        managed,
        {n: _plain_server(cast(Json, s)) for n, s in resolved.items()},
    )
    new = {**current, "mcpServers": servers}
    cfg.parent.mkdir(parents=True, exist_ok=True)
    _record(written, resolved)
    if present and current == new:
        return True
    fs.atomic_write(cfg, jsonfile.pretty(new), mode=0o600)
    target.changes.note(f"updated {label} MCP servers")
    ui.info(f"Updated {label} MCP servers in {_home_path(target, cfg)}")
    return True


def _home_path(target: Target, path: Path) -> str:
    return f"~/{path.relative_to(target.home)}"


def write_antigravity(target: Target, resolved: Json, written: Path, roster: set[str]) -> bool:
    return _write_mcp_servers_json(
        target,
        target.home / ".gemini/config/mcp_config.json",
        "Antigravity",
        resolved,
        written,
        roster,
    )


def write_topsoil(target: Target, resolved: Json, written: Path, roster: set[str]) -> bool:
    """Merge into ~/.topsoil/mcp.json. Topsoil reads Claude's stdio/http/sse shape."""
    cfg = target.home / ".topsoil/mcp.json"
    try:
        current = jsonfile.load_object(cfg, empty={})
    except ValueError:
        ui.warn("Could not parse ~/.topsoil/mcp.json — leaving Topsoil MCP unchanged")
        return False
    present = current is not None and cfg.stat().st_size > 0
    current = current or {}
    managed = roster | set(_previous(written))
    servers = _managed(
        cast(Json, current.get("mcpServers") or {}),
        managed,
        {n: _claude_server(cast(Json, s)) for n, s in resolved.items()},
    )
    new = {**current, "mcpServers": servers}
    cfg.parent.mkdir(parents=True, exist_ok=True)
    _record(written, resolved)
    if present and current == new:
        cfg.chmod(0o600)
        return True
    fs.atomic_write(cfg, jsonfile.pretty(new), mode=0o600)
    target.changes.note("updated Topsoil MCP servers")
    ui.info("Updated Topsoil MCP servers in ~/.topsoil/mcp.json")
    return True


type Writer = Callable[[Target, Json, Path, set[str]], bool]

WRITERS: dict[str, Writer] = {
    "claude": write_claude,
    "grok": write_grok,
    "opencode": write_opencode,
    "antigravity": write_antigravity,
    "topsoil": write_topsoil,
}


def _still_written(target: Target, harness: str, written: Path) -> bool:
    """True when every name this harness was last given is still in its config."""
    if not written.is_file():
        return False
    names = [n for n in written.read_text().splitlines() if n]
    if harness == "grok":
        cfg = grok.config_path(target)
        if not cfg.is_file():
            return False
        text = f"\n{cfg.read_text()}\n"
        return all(f"\n[mcp_servers.{n}]\n" in text for n in names) and (
            not (target.home / ".cursor").is_dir()
            or _still_written(target, "grok-desktop", _desktop_record(written))
        )
    cfg = {
        "claude": target.home / ".claude.json",
        "opencode": opencode.config_dir(target) / "opencode.json",
        "antigravity": target.home / ".gemini/config/mcp_config.json",
        "topsoil": target.home / ".topsoil/mcp.json",
        "grok-desktop": target.home / ".cursor/mcp.json",
    }[harness]
    try:
        data: object = json.loads(cfg.read_text())
        holder = cast(Json, data)["mcp"] if harness == "opencode" else data
        servers = cast(Json, holder)["servers" if harness == "opencode" else "mcpServers"]
        return all(cast(Json, servers).get(n) is not None for n in names)
    except OSError, ValueError, KeyError, TypeError, AttributeError:
        return not names and cfg.is_file()


def _hash(roster_file: Path, env_mcp: Path | None, profile_mcp: Json, harnesses: list[str]) -> str:
    def digest(path: Path) -> str:
        return f"{hashlib.sha256(path.read_bytes()).hexdigest()}  -\n"

    text = (
        digest(roster_file)
        + (digest(env_mcp) if env_mcp else "no-env-mcp\n")
        + jsonfile.compact(profile_mcp, sort_keys=True)
        + "\n"
        + "".join(f"{h}\n" for h in harnesses)
    )
    return hashlib.sha256(text.encode()).hexdigest()


def generate(target: Target, *, force: bool = False) -> None:
    """Write the enabled MCP servers into every enabled harness.

    ``force`` (or FORCE_MCP_REGEN=true) ignores the unchanged-inputs skip.
    """
    force = force or os.environ.get("FORCE_MCP_REGEN") == "true"
    roster_file = target.ai / "mcp-servers.json.tpl"
    if not roster_file.is_file():
        ui.warn(f"Shared MCP config not found: {roster_file}")
        return
    harnesses: list[str] = []
    for h in target.harnesses:
        if h == "opencode" and not opencode.config_dir(target).is_dir():
            ui.info("~/.config/opencode not stowed yet — skipping OpenCode MCP")
            continue
        harnesses.append(h)
    if not harnesses:
        ui.info("No AI harness enabled — skipping MCP config")
        return

    try:
        roster = jsonfile.load_object(roster_file) or {}
    except ValueError:
        ui.warn("Could not read the MCP roster — leaving MCP configs unchanged")
        return
    profile_mcp = _profile_mcp(target.profile)
    env_name = env.current_name(target.home)
    env_mcp = env.envs_dir() / env_name / "mcp.json" if env_name else None
    if env_mcp is not None and not env_mcp.is_file():
        env_mcp = None
    unknown = sorted(
        {*profile_mcp.get("enable", []), *profile_mcp.get("override", {})} - set(roster)
    )
    if unknown:
        ui.warn(f"Profile MCP names not in the roster (ignored): {', '.join(unknown)}")
    enabled = _enabled(roster, profile_mcp)

    cache = target.home / ".cache/dotfiles"
    hash_file = cache / "mcp-servers.hash"
    current_hash = _hash(roster_file, env_mcp, profile_mcp, harnesses)
    if (
        not force
        and hash_file.is_file()
        and hash_file.read_text() == current_hash
        and all(_still_written(target, h, cache / f"{h}-mcp-servers") for h in harnesses)
    ):
        ui.info("MCP config unchanged — skipping 1Password injection")
        return

    if env_mcp is not None:
        try:
            overlay = jsonfile.load_object(env_mcp)
        except ValueError:
            overlay = None
        if overlay is None:
            ui.warn(f"Env MCP overlay is not a JSON object: {env_mcp}")
            ui.warn(f"Could not merge {env_mcp} — leaving MCP configs unchanged")
            return
        if stray := [n for n in overlay if n not in roster]:
            ui.warn(f"Env MCP overlay names not in the roster (ignored): {', '.join(stray)}")
        try:
            roster = merge_env_overlay(roster, overlay)
        except ValueError as err:
            ui.warn(str(err))
            ui.warn(f"Could not merge {env_mcp} — leaving MCP configs unchanged")
            return

    resolved = resolve_secrets(select(roster, enabled, profile_mcp, target.home))

    # The hash is saved only when every harness took the write, so a failed one is
    # retried on the next run instead of looking fresh.
    cache.mkdir(parents=True, exist_ok=True)
    names = set(roster)
    failed = False
    for h in harnesses:
        if not WRITERS[h](target, resolved, cache / f"{h}-mcp-servers", names):
            failed = True
    if failed:
        hash_file.unlink(missing_ok=True)
    else:
        hash_file.write_text(current_hash)

    # One reload covers both opencode.json writers: when the OpenCode install has not run
    # yet in this process, it runs first so its own write lands before the reload.
    if opencode.reload_pending():
        from dotcli.engine import handlers

        handlers.run_once("install_ai_opencode")
        opencode.reload_service()
