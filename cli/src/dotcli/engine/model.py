"""Typed views of manifest.yaml, profiles/*.yaml, tombstones.yaml and ai/models.yaml.

Each loader reads one file and checks it against the schema in docs/manifest.md,
docs/profiles.md and docs/tombstones.md. Problems name the file and the key. A loader
raises one DotError listing every problem, or, given an ``errors`` list, appends to it
and returns what it could read, so ``dot self check`` can report all files at once.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, cast

from dotcli.core import paths
from dotcli.core.errors import DotError

HARNESSES = ("claude", "grok", "opencode", "antigravity", "topsoil")
PKG_MANAGERS = ("arch", "apt", "brew", "dnf")
PREDICATES = (
    "linux",
    "darwin",
    "wsl",
    "amazonlinux",
    "omarchy",
    "hyprland",
    "fprintd",
    "sandbox",
    "x86_64",
    "aarch64",
)
CHECK_ROOTS = ("apps", "xdg_config", "xdg_data", "xdg_state", "xdg_cache", "home")
TOMBSTONE_ROOTS = ("xdg_config", "xdg_data", "xdg_state", "xdg_cache", "home")
MCP_OVERRIDE_FIELDS = ("command", "args", "env", "url", "headers", "type")

type Kind = Literal["tool", "config", "bundle"]
type ConfigType = Literal["stow", "handler"]


@dataclass(frozen=True)
class Release:
    repo: str | None = None
    asset: str | None = None
    latest: str | None = None
    url: str | None = None
    bin: tuple[str, ...] = ()
    sums: str | None = None
    os: dict[str, str] = field(default_factory=dict[str, str])
    arch: dict[str, str] = field(default_factory=dict[str, str])
    auto_update: bool = False


@dataclass(frozen=True)
class Install:
    packages: dict[str, str] = field(default_factory=dict[str, str])
    """Package-manager name (arch, apt, brew, dnf) to package; empty values left out."""
    release: Release | None = None
    script: str | None = None
    command: str | None = None
    check: str | None = None


@dataclass(frozen=True)
class Config:
    type: ConfigType
    package: str | None = None
    handler: str | None = None


@dataclass(frozen=True)
class Item:
    name: str
    description: str
    install: Install | None = None
    config: Config | None = None
    post_install: tuple[str, ...] = ()
    requires: tuple[str, ...] = ()

    @property
    def kind(self) -> Kind:
        if self.install and self.config:
            return "bundle"
        return "tool" if self.install else "config"

    @property
    def command(self) -> str:
        return (self.install and self.install.command) or self.name

    @property
    def config_package(self) -> str:
        return (self.config and self.config.package) or self.name


@dataclass(frozen=True)
class Manifest:
    items: dict[str, Item]


@dataclass(frozen=True)
class ModelEntry:
    model: str
    effort: str | None = None
    cli_model: str | None = None


type Models = dict[str, dict[str, ModelEntry]]


@dataclass(frozen=True)
class Mcp:
    enable: tuple[str, ...] | None = None
    """None when the profile does not set it: the roster's defaults apply."""
    override: dict[str, dict[str, object]] = field(default_factory=dict[str, dict[str, object]])


@dataclass(frozen=True)
class GitIdentity:
    name: str
    email: str


@dataclass(frozen=True)
class Profile:
    name: str
    description: str = ""
    requires: tuple[str, ...] = ()
    core_extras: tuple[str, ...] = ()
    items: tuple[str, ...] = ()
    ai_default: str | None = None
    mcp: Mcp | None = None
    models: Models = field(default_factory=dict[str, dict[str, ModelEntry]])
    git: GitIdentity | None = None


@dataclass(frozen=True)
class Tombstone:
    id: str
    description: str
    requires: tuple[str, ...] = ()
    paths: tuple[tuple[str, str], ...] = ()
    """(root, name) pairs, roots in TOMBSTONE_ROOTS order."""


# ─── Reading and checking ─────────────────────────────────────────────────────


def display(path: Path) -> str:
    """``path`` relative to the dotfiles checkout when it is inside it."""
    try:
        return str(path.resolve().relative_to(paths.dotfiles_dir()))
    except ValueError:
        return str(path)


class _Schema:
    def __init__(self, src: str) -> None:
        self.src = src
        self.errors: list[str] = []

    def error(self, key: str, problem: str) -> None:
        self.errors.append(f"{self.src}: {key}: {problem}")

    def mapping(self, value: object, key: str) -> dict[str, object] | None:
        if isinstance(value, dict):
            return cast(dict[str, object], value)
        self.error(key, "expected a mapping")
        return None

    def only(self, data: Mapping[str, object], allowed: tuple[str, ...], prefix: str) -> None:
        for name in data:
            if name not in allowed:
                self.error(f"{prefix}{name}", f"unknown key (expected one of {', '.join(allowed)})")

    def string(
        self, data: Mapping[str, object], name: str, prefix: str, *, required: bool = False
    ) -> str | None:
        value = data.get(name)
        if value is None:
            if required:
                self.error(f"{prefix}{name}", "required")
            return None
        if isinstance(value, str):
            return value
        self.error(f"{prefix}{name}", "expected a string")
        return None

    def strings(self, data: Mapping[str, object], name: str, prefix: str) -> tuple[str, ...]:
        value = data.get(name)
        if value is None:
            return ()
        if isinstance(value, list) and all(isinstance(v, str) for v in cast(list[object], value)):
            return tuple(cast(list[str], value))
        self.error(f"{prefix}{name}", "expected a list of strings")
        return ()

    def string_map(self, data: Mapping[str, object], name: str, prefix: str) -> dict[str, str]:
        value = data.get(name)
        if value is None:
            return {}
        if isinstance(value, dict) and all(
            isinstance(k, str) and isinstance(v, str)
            for k, v in cast(dict[object, object], value).items()
        ):
            return cast(dict[str, str], value)
        self.error(f"{prefix}{name}", "expected a mapping of strings")
        return {}

    def predicates(self, data: Mapping[str, object], prefix: str) -> tuple[str, ...]:
        found = self.strings(data, "requires", prefix)
        for pred in found:
            if pred not in PREDICATES:
                self.error(
                    f"{prefix}requires",
                    f"unknown predicate {pred!r} (known: {', '.join(PREDICATES)})",
                )
        return found


def _read(path: Path, schema: _Schema) -> dict[str, object] | None:
    import yaml

    try:
        text = path.read_text()
    except FileNotFoundError:
        schema.errors.append(f"{schema.src}: not found")
        return None
    try:
        data: object = yaml.safe_load(text)
    except yaml.YAMLError as err:
        schema.errors.append(f"{schema.src}: invalid YAML: {err}")
        return None
    if data is None:
        return {}
    if not isinstance(data, dict):
        schema.error("top level", "expected a mapping")
        return None
    return cast(dict[str, object], data)


def _load[T](
    path: Path,
    parse: Callable[[dict[str, object], _Schema], T],
    empty: T,
    errors: list[str] | None,
) -> T:
    schema = _Schema(display(path))
    data = _read(path, schema)
    result = empty if data is None else parse(data, schema)
    if errors is not None:
        errors.extend(schema.errors)
    elif schema.errors:
        raise DotError("\n".join(schema.errors))
    return result


# ─── manifest.yaml ────────────────────────────────────────────────────────────


def _release(data: dict[str, object], s: _Schema, prefix: str) -> Release:
    s.only(
        data, ("repo", "asset", "latest", "url", "bin", "sums", "os", "arch", "auto_update"), prefix
    )
    bin_value = data.get("bin")
    if isinstance(bin_value, str):
        bins: tuple[str, ...] = (bin_value,)
    else:
        bins = s.strings(data, "bin", prefix)
    auto_update = data.get("auto_update", False)
    if not isinstance(auto_update, bool):
        s.error(f"{prefix}auto_update", "expected true or false")
        auto_update = False
    return Release(
        repo=s.string(data, "repo", prefix),
        asset=s.string(data, "asset", prefix),
        latest=s.string(data, "latest", prefix),
        url=s.string(data, "url", prefix),
        bin=bins,
        sums=s.string(data, "sums", prefix),
        os=s.string_map(data, "os", prefix),
        arch=s.string_map(data, "arch", prefix),
        auto_update=auto_update,
    )


def parse_release(text: str, src: str = "release spec") -> Release:
    """A release spec given as JSON, checked like a manifest ``install.release``."""
    schema = _Schema(src)
    try:
        value: object = json.loads(text)
    except ValueError as err:
        raise DotError(f"{src}: not JSON: {err}") from err
    data = schema.mapping(value, "release")
    spec = _release(data, schema, "") if data is not None else Release()
    if schema.errors:
        raise DotError("\n".join(schema.errors))
    return spec


def _install(data: dict[str, object], s: _Schema, prefix: str) -> Install:
    s.only(data, (*PKG_MANAGERS, "release", "script", "command", "check"), prefix)
    packages: dict[str, str] = {}
    for pm in PKG_MANAGERS:
        value = s.string(data, pm, prefix)
        if value:
            packages[pm] = value
    release = None
    if data.get("release") is not None:
        release_data = s.mapping(data["release"], f"{prefix}release")
        if release_data is not None:
            release = _release(release_data, s, f"{prefix}release.")
    check = s.string(data, "check", prefix)
    if check is not None and check.partition(":")[0] not in CHECK_ROOTS:
        s.error(f"{prefix}check", f"expected <root>:<path>, root one of {', '.join(CHECK_ROOTS)}")
    return Install(
        packages=packages,
        release=release,
        script=s.string(data, "script", prefix),
        command=s.string(data, "command", prefix),
        check=check,
    )


def _config(data: dict[str, object], s: _Schema, prefix: str) -> Config | None:
    s.only(data, ("type", "package", "handler"), prefix)
    kind = s.string(data, "type", prefix, required=True)
    package = s.string(data, "package", prefix)
    handler = s.string(data, "handler", prefix)
    if kind == "stow":
        if handler is not None:
            s.error(f"{prefix}handler", "only for type: handler")
        return Config("stow", package=package)
    if kind == "handler":
        if not handler:
            s.error(f"{prefix}handler", "required for type: handler")
        if package is not None:
            s.error(f"{prefix}package", "only for type: stow")
        return Config("handler", handler=handler)
    if kind is not None:
        s.error(f"{prefix}type", f"expected stow or handler, not {kind!r}")
    return None


def _item(name: str, data: dict[str, object], s: _Schema) -> Item:
    prefix = f"{name}."
    s.only(data, ("description", "install", "config", "post_install", "requires"), prefix)
    install = None
    if data.get("install") is not None:
        install_data = s.mapping(data["install"], f"{prefix}install")
        if install_data is not None:
            install = _install(install_data, s, f"{prefix}install.")
    config = None
    if data.get("config") is not None:
        config_data = s.mapping(data["config"], f"{prefix}config")
        if config_data is not None:
            config = _config(config_data, s, f"{prefix}config.")
    if data.get("install") is None and data.get("config") is None:
        s.error(name, "needs an install or a config block")
    return Item(
        name=name,
        description=s.string(data, "description", prefix, required=True) or "",
        install=install,
        config=config,
        post_install=s.strings(data, "post_install", prefix),
        requires=s.predicates(data, prefix),
    )


def _manifest(data: dict[str, object], s: _Schema) -> Manifest:
    items: dict[str, Item] = {}
    for name, value in data.items():
        item_data = s.mapping(value, name)
        if item_data is not None:
            items[name] = _item(name, item_data, s)
    return Manifest(items)


def load_manifest(path: Path, errors: list[str] | None = None) -> Manifest:
    return _load(path, _manifest, Manifest({}), errors)


# ─── ai/models.yaml and profile models ────────────────────────────────────────


def _models(data: dict[str, object], s: _Schema, prefix: str = "") -> Models:
    models: Models = {}
    for job, value in data.items():
        harnesses = s.mapping(value, f"{prefix}{job}")
        if harnesses is None:
            continue
        entries: dict[str, ModelEntry] = {}
        for harness, entry_value in harnesses.items():
            key = f"{prefix}{job}.{harness}"
            if harness not in HARNESSES:
                s.error(key, f"unknown harness (expected one of {', '.join(HARNESSES)})")
                continue
            entry = s.mapping(entry_value, key)
            if entry is None:
                continue
            s.only(entry, ("model", "effort", "cli_model"), f"{key}.")
            model = s.string(entry, "model", f"{key}.", required=True)
            if model is not None:
                entries[harness] = ModelEntry(
                    model,
                    s.string(entry, "effort", f"{key}."),
                    s.string(entry, "cli_model", f"{key}."),
                )
        models[job] = entries
    return models


def load_models(path: Path, errors: list[str] | None = None) -> Models:
    return _load(path, _models, {}, errors)


# ─── profiles/*.yaml ──────────────────────────────────────────────────────────


def _mcp(data: dict[str, object], s: _Schema) -> Mcp:
    s.only(data, ("enable", "override"), "mcp.")
    enable = s.strings(data, "enable", "mcp.") if data.get("enable") is not None else None
    override: dict[str, dict[str, object]] = {}
    if data.get("override") is not None:
        servers = s.mapping(data["override"], "mcp.override")
        for server, value in (servers or {}).items():
            fields = s.mapping(value, f"mcp.override.{server}")
            if fields is not None:
                s.only(fields, MCP_OVERRIDE_FIELDS, f"mcp.override.{server}.")
                override[server] = fields
    return Mcp(enable=enable, override=override)


def _git(data: dict[str, object], s: _Schema) -> GitIdentity | None:
    s.only(data, ("name", "email"), "git.")
    name = s.string(data, "name", "git.", required=True)
    email = s.string(data, "email", "git.", required=True)
    return GitIdentity(name, email) if name and email else None


def _profile(data: dict[str, object], s: _Schema) -> Profile:
    s.only(
        data,
        ("name", "description", "requires", "core_extras", "items", "ai", "mcp", "models", "git"),
        "",
    )
    ai_default = None
    if data.get("ai") is not None:
        ai = s.mapping(data["ai"], "ai")
        if ai is not None:
            s.only(ai, ("default",), "ai.")
            ai_default = s.string(ai, "default", "ai.")
    mcp = None
    if data.get("mcp") is not None:
        mcp_data = s.mapping(data["mcp"], "mcp")
        if mcp_data is not None:
            mcp = _mcp(mcp_data, s)
    models: Models = {}
    if data.get("models") is not None:
        models_data = s.mapping(data["models"], "models")
        if models_data is not None:
            models = _models(models_data, s, "models.")
    git = None
    if data.get("git") is not None:
        git_data = s.mapping(data["git"], "git")
        if git_data is not None:
            git = _git(git_data, s)
    return Profile(
        name=s.string(data, "name", "", required=True) or "",
        description=s.string(data, "description", "") or "",
        requires=s.predicates(data, ""),
        core_extras=s.strings(data, "core_extras", ""),
        items=s.strings(data, "items", ""),
        ai_default=ai_default,
        mcp=mcp,
        models=models,
        git=git,
    )


def load_profile(path: Path, errors: list[str] | None = None) -> Profile:
    return _load(path, _profile, Profile(name=path.stem), errors)


# ─── tombstones.yaml ──────────────────────────────────────────────────────────


def _tombstones(data: dict[str, object], s: _Schema) -> tuple[Tombstone, ...]:
    stones: list[Tombstone] = []
    for tomb_id, value in data.items():
        entry = s.mapping(value, tomb_id)
        if entry is None:
            continue
        prefix = f"{tomb_id}."
        s.only(entry, ("description", "requires", *TOMBSTONE_ROOTS), prefix)
        stones.append(
            Tombstone(
                id=tomb_id,
                description=s.string(entry, "description", prefix, required=True) or "",
                requires=s.predicates(entry, prefix),
                paths=tuple(
                    (root, name)
                    for root in TOMBSTONE_ROOTS
                    for name in s.strings(entry, root, prefix)
                ),
            )
        )
    return tuple(stones)


def tombstone_name_ok(name: str) -> bool:
    """One path segment, so a removal stays inside its root; a leading dot is fine."""
    return bool(name) and not any(bad in name for bad in ("/", "\\", "..")) and name != "."


def load_tombstones(path: Path, errors: list[str] | None = None) -> tuple[Tombstone, ...]:
    """No file means no tombstones."""
    if not path.exists():
        return ()
    return _load(path, _tombstones, (), errors)
