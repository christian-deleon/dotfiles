"""Edits to Grok's live ``config.toml`` that leave the rest of the file byte-for-byte.

Grok mutates that file at runtime, so it is never parsed and re-emitted. Instead its
tables are spliced: ``[mcp_servers.*]`` is replaced with the wanted set (whose names also
leave ``[tools] disabled_mcp_servers``), ``[compat.claude]`` is forced off (the Claude
adapter fills ~/.claude, so scanning it would load everything twice), ``[compat.cursor]``
rules and hooks are forced off (~/.cursor holds the desktop app's copies) and
``[folder_trust]`` is forced off. An overlay upserts Grok-only settings: ``model.*``
tables are replaced where they stand, other keys upsert, and MCP tables are ignored
because the profile owns MCP.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Mapping
from itertools import dropwhile
from typing import cast

import tomlkit

from dotcli.core import ui

type Table = tuple[str | None, list[str]]

_TABLE = re.compile(r"^\[\[?([^]]+)\]\]?\s*(?:#.*)?$")
_KEY = re.compile(r"^([A-Za-z0-9_]+)\s*=")
_DISABLED_MCP = re.compile(r"^disabled_mcp_servers\s*=")
_STRING = re.compile(r'"((?:[^"\\]|\\.)*)"')

COMPAT_CLAUDE = """\
[compat.claude]
skills = false
rules = false
agents = false
mcps = false
hooks = false
sessions = false
"""

COMPAT_CURSOR = """\
[compat.cursor]
rules = false
hooks = false
"""

FOLDER_TRUST_OFF = """\
[folder_trust]
enabled = false
"""


def parse_tables(text: str) -> tuple[list[str], list[Table]]:
    """The lines before the first table, then each table's header and lines."""
    preamble: list[str] = []
    tables: list[Table] = []
    header: str | None = None
    lines: list[str] = []
    for line in text.splitlines(keepends=True):
        match = _TABLE.match(line)
        if match:
            if header is not None:
                tables.append((header, lines))
            header, lines = match.group(1), [line]
        elif header is None:
            preamble.append(line)
        else:
            lines.append(line)
    if header is not None:
        tables.append((header, lines))
    return preamble, tables


def _under(header: str, name: str) -> bool:
    return header == name or header.startswith(f"{name}.")


def _forced(header: str | None) -> bool:
    """Tables merge_config writes at the end of the file, in a fixed order."""
    return header is not None and any(
        _under(header, name)
        for name in ("compat.claude", "compat.cursor", "folder_trust", "mcp_servers")
    )


def _blank(line: str) -> bool:
    return line.strip() == ""


def _in_place(live: list[str], new: list[str]) -> list[str]:
    """``new`` where ``live`` was, keeping the blank lines that separated ``live`` from
    the next table."""
    gap = len(live) - len(list(dropwhile(_blank, reversed(live))))
    core = list(reversed(list(dropwhile(_blank, reversed(new)))))
    if core:
        core[-1] = _ends_line(core[-1])
    return core + live[len(live) - gap :]


def toml_value(value: object) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int | float):
        return str(value)
    if isinstance(value, str):
        return tomlkit.string(value).as_string()
    if isinstance(value, list):
        return "[ " + ", ".join(toml_value(v) for v in cast(list[object], value)) + " ]"
    raise TypeError(f"unsupported TOML value: {type(value).__name__}")


def _kv(key: str, value: object) -> str:
    return f"{key} = {toml_value(value)}\n"


def _inline_table(mapping: Mapping[str, object]) -> str:
    return "{ " + ", ".join(f"{k} = {toml_value(v)}" for k, v in mapping.items()) + " }"


def _mcp_tables(servers: Mapping[str, object], enabled: Collection[str]) -> str:
    chunks: list[str] = []
    for name, value in servers.items():
        if not isinstance(value, dict):
            continue
        spec = cast(dict[str, object], value)
        lines = [f"[mcp_servers.{name}]\n"]
        url = spec.get("url")
        if (
            str(spec.get("type") or "").lower() in {"http", "sse", "streamable-http", "remote"}
            or url
        ):
            if url:
                lines.append(_kv("url", url))
            headers = spec.get("headers")
            if isinstance(headers, dict) and headers:
                lines.append(f"headers = {_inline_table(cast(dict[str, object], headers))}\n")
        else:
            command = spec.get("command")
            if command:
                lines.append(_kv("command", command))
            args = spec.get("args")
            if isinstance(args, list) and args:
                lines.append(_kv("args", cast(list[object], args)))
            env = spec.get("env")
            if isinstance(env, dict) and env:
                lines.append(f"env = {_inline_table(cast(dict[str, object], env))}\n")
        lines.append(_kv("enabled", name in enabled))
        chunks.append("".join(lines))
    return "\n".join(chunks)


def _ends_line(text: str) -> str:
    return text if text.endswith("\n") or text == "" else text + "\n"


def _brackets(text: str) -> int:
    return text.count("[") - text.count("]") + text.count("{") - text.count("}")


def _open_depth(line: str) -> int:
    """How many brackets and braces the value on this ``key = value`` line leaves open."""
    return _brackets(line.split("=", 1)[1]) if "=" in line else 0


def _overlay_kvs(lines: list[str]) -> dict[str, str]:
    kvs: dict[str, str] = {}
    for line in lines[1:]:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and (match := _KEY.match(stripped)):
            kvs[match.group(1)] = _ends_line(line)
    return kvs


def _upsert_table(live: list[str], overlay: list[str]) -> list[str]:
    kvs = _overlay_kvs(overlay)
    seen: set[str] = set()
    out = [live[0]]
    i = 1
    while i < len(live):
        line = live[i]
        stripped = line.strip()
        match = _KEY.match(stripped) if stripped and not stripped.startswith("#") else None
        if match and match.group(1) in kvs:
            if match.group(1) not in seen:
                out.append(kvs[match.group(1)])
                seen.add(match.group(1))
            depth = _open_depth(line)
            i += 1
            while i < len(live) and depth > 0:
                depth += _brackets(live[i])
                i += 1
            continue
        out.append(line)
        i += 1
    missing = [kvs[k] for k in kvs if k not in seen]
    if missing:
        trail: list[str] = []
        while out and out[-1].strip() == "":
            trail.append(out.pop())
        if out and not out[-1].endswith("\n"):
            out[-1] += "\n"
        out.extend(missing)
        out.extend(reversed(trail))
    return out


def overlay_config(original: str, overlay: str, source: str = "overlay") -> str:
    """``original`` with the overlay's tables upserted."""
    preamble, live_tables = parse_tables(original)
    _, overlay_tables = parse_tables(overlay)
    if any(h is not None and _under(h, "mcp_servers") for h, _ in overlay_tables):
        ui.warn(f"ignoring [mcp_servers.*] in {source} — MCP comes from the profile's mcp: block")
        overlay_tables = [t for t in overlay_tables if not (t[0] and _under(t[0], "mcp_servers"))]

    by_header = {h: lines for h, lines in overlay_tables if h is not None}
    kept: list[Table] = []
    seen: set[str] = set()
    for header, lines in live_tables:
        if header is not None and header in seen and header.startswith("model."):
            continue
        if header is not None and header in by_header:
            new = by_header[header]
            replace = header.startswith("model.")
            lines = _in_place(lines, new) if replace else _upsert_table(lines, new)
        kept.append((header, lines))
        if header is not None:
            seen.add(header)
    extras = [
        lines for header, lines in overlay_tables if header is not None and header not in seen
    ]

    # New tables go before the tables merge_config keeps at the end.
    split = len(kept)
    while split and _forced(kept[split - 1][0]):
        split -= 1
    body = "".join(preamble) + "".join("".join(lines) for _, lines in kept[:split])
    for lines in [*extras, *(lines for _, lines in kept[split:])]:
        if body and not body.endswith("\n\n"):
            body = _ends_line(body) + "\n"
        body += "".join(lines)
    return _ends_line(body)


def _drop_from_disabled(lines: list[str], names: Collection[str]) -> list[str]:
    """Take ``names`` out of a table's ``disabled_mcp_servers`` array (may span lines)."""
    out: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if not _DISABLED_MCP.match(line.strip()):
            out.append(line)
            i += 1
            continue
        block = [line]
        depth = _open_depth(line)
        i += 1
        while i < len(lines) and depth > 0:
            depth += lines[i].count("[") - lines[i].count("]")
            block.append(lines[i])
            i += 1
        body = "".join(re.sub(r"#.*", "", part) for part in block)
        current = _STRING.findall(body.split("=", 1)[1])
        kept = [n for n in current if n not in names]
        out.extend(block if kept == current else [_kv("disabled_mcp_servers", kept)])
    return out


def merge_config(
    original: str,
    servers: Mapping[str, object] | None = None,
    enabled: Collection[str] = (),
) -> str:
    """``original`` with compat and folder trust forced off and, given ``servers``,
    every MCP table replaced by them (``enabled`` ones switched on).

    Those tables always end the file, compat first and MCP last, so a run that leaves
    MCP alone does not reorder what the last MCP merge wrote.
    """
    preamble, tables = parse_tables(original)
    kept = [
        _drop_from_disabled(lines, enabled) if header == "tools" else lines
        for header, lines in tables
        if not _forced(header)
    ]
    body = _ends_line("".join(preamble) + "".join("".join(lines) for lines in kept))
    if body and not body.endswith("\n\n"):
        body += "\n"
    extras = [COMPAT_CLAUDE, COMPAT_CURSOR, FOLDER_TRUST_OFF]
    if servers is not None:
        block = _mcp_tables(servers, enabled)
    else:
        mcp = [lines for h, lines in tables if h is not None and _under(h, "mcp_servers")]
        block = "".join("".join(lines) for lines in mcp).rstrip("\n")
    if block:
        extras.append(block)
    return _ends_line(body + "\n".join(_ends_line(block) for block in extras))
