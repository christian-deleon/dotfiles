"""Prebuilt release binaries from a manifest item's ``install.release`` (docs/manifest.md).

The latest tag comes from the ``/releases/latest`` redirect, not the rate-limited API.
Templates take ``{version}`` (the tag without a leading v), ``{tag}``, ``{os}`` and
``{arch}``; ``sums`` also takes ``{asset}``. Binaries land in the bin dir, mode 755,
without sudo, and the installed tag is kept in the state dir for upgrades.
"""

from __future__ import annotations

import hashlib
import os
import platform
import re
import shutil
import tarfile
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path

from dotcli.core import changes, net, paths, proc, ui
from dotcli.core.errors import DotError
from dotcli.engine.model import Item, Manifest, Release

_REDIRECTS = (301, 302, 303, 307, 308)
_TAG = re.compile(r"^[A-Za-z0-9._+-]+$")


@dataclass(frozen=True)
class Resolved:
    latest: str
    """URL whose redirect (or body) names the latest tag."""
    url: str
    """Download URL; still holds ``{tag}`` and ``{version}``."""
    sums: str
    bins: tuple[str, ...]


def host() -> tuple[str, str]:
    """This host as release names: linux|darwin and x86_64|aarch64."""
    system = platform.system()
    os_name = {"Linux": "linux", "Darwin": "darwin"}.get(system, system)
    machine = platform.machine()
    arch = {"amd64": "x86_64", "arm64": "aarch64"}.get(machine, machine)
    return os_name, arch


def bin_dir() -> Path:
    return paths.bin_dir()


def state_dir() -> Path:
    return paths.state_dir() / "releases"


def path_with_bin_dir() -> str:
    dirs = [str(bin_dir()), *os.environ.get("PATH", "").split(os.pathsep)]
    return os.pathsep.join(d for d in dirs if d)


def fill(template: str, **values: str) -> str:
    """Replace each ``{key}`` with its value, literally."""
    for key, value in values.items():
        template = template.replace(f"{{{key}}}", value)
    return template


def resolve(
    spec: Release, default_bins: tuple[str, ...], os_name: str, arch: str
) -> Resolved | str:
    """The spec for one os/arch, or why it has no release there."""
    upstream_os = (spec.os or {"linux": "linux"}).get(os_name)
    upstream_arch = (spec.arch or {"x86_64": "x86_64", "aarch64": "aarch64"}).get(arch)
    if upstream_os is None:
        return f"no release for {os_name}"
    if upstream_arch is None:
        return f"no release for {os_name}/{arch}"
    if spec.repo is None and (spec.latest is None or spec.url is None):
        return "release needs repo, or latest and url"
    latest = spec.latest or f"https://github.com/{spec.repo}/releases/latest"
    url = spec.url or f"https://github.com/{spec.repo}/releases/download/{{tag}}/{spec.asset}"
    return Resolved(
        latest=latest,
        url=fill(url, os=upstream_os, arch=upstream_arch),
        sums=fill(spec.sums or "", os=upstream_os, arch=upstream_arch),
        bins=spec.bin or default_bins,
    )


def latest_tag(url: str, hops: int = 0) -> str:
    """The tag behind a "latest" URL: the last path segment of a redirect when it looks
    like a version, or the first line of a 200 body. Other redirects are followed, at
    most five."""
    try:
        answer = net.probe(url)
    except OSError as err:
        raise DotError(f"Could not reach {url}") from err
    if answer.code in _REDIRECTS:
        location = answer.location.rstrip("/")
        segment = location.rsplit("/", 1)[-1]
        if re.match(r"^v?[0-9]", segment):
            tag = segment
        elif not location or hops >= 5:
            raise DotError(f"No release tag found at {url}")
        else:
            return latest_tag(location, hops + 1)
    elif answer.code == 200:
        tag = "".join(answer.body.split("\n", 1)[0].split())
    else:
        raise DotError(f"{url} answered HTTP {answer.code}")
    if tag in ("", "releases", "latest") or not _TAG.match(tag):
        raise DotError(f"No release tag found at {url}")
    return tag


def expected_sum(text: str, asset: str) -> str | None:
    """The hash for ``asset``: its ``<hash>  <asset>`` line, or the only hash in a
    one-line file."""
    rows = [line.split() for line in text.splitlines() if line.split()]
    for fields in rows:
        if len(fields) > 1 and fields[1].removeprefix("*").removeprefix("./") == asset:
            return fields[0]
    if len(rows) == 1 and len(rows[0]) == 1:
        return rows[0][0]
    return None


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _extract(archive: Path, asset: str, into: Path, bins: tuple[str, ...], name: str) -> None:
    if asset.endswith((".tar.gz", ".tgz", ".tar.xz")):
        with tarfile.open(archive) as tar:
            tar.extractall(into, filter="data")
    elif asset.endswith(".zip"):
        with zipfile.ZipFile(archive) as zipped:
            zipped.extractall(into)
    else:
        if len(bins) != 1:
            raise DotError(f"{asset} is a single file but {name} lists several binaries")
        archive.replace(into / bins[0])


def _find(into: Path, binary: str) -> Path | None:
    for pattern in (binary, f"*/{binary}", f"bin/{binary}", f"*/bin/{binary}"):
        for candidate in sorted(into.glob(pattern)):
            if candidate.is_file():
                return candidate
    return None


def fetch(name: str, found: Resolved, dest: Path) -> str:
    """Download, verify and install one release into ``dest``; returns its tag."""
    tag = latest_tag(found.latest)
    version = tag.removeprefix("v")
    url = fill(found.url, tag=tag, version=version)
    asset = url.rsplit("/", 1)[-1]
    with tempfile.TemporaryDirectory(prefix="dot-release.") as scratch:
        tmp = Path(scratch)
        ui.info(f"Downloading {name} {tag} ({asset})...")
        try:
            net.download(url, tmp / asset)
        except OSError as err:
            raise DotError(f"Download failed: {url}") from err
        if found.sums:
            sums = fill(found.sums, tag=tag, version=version, asset=asset)
            if "://" not in sums:
                sums = f"{url.rsplit('/', 1)[0]}/{sums}"
            try:
                net.download(sums, tmp / ".sums")
            except OSError as err:
                raise DotError(f"Could not download checksums: {sums}") from err
            want = expected_sum((tmp / ".sums").read_text(errors="replace"), asset)
            if want is None:
                raise DotError(f"No checksum for {asset} in {sums}")
            got = _sha256(tmp / asset)
            if got != want:
                raise DotError(f"Checksum mismatch for {asset} (expected {want}, got {got})")
        into = tmp / "x"
        into.mkdir()
        try:
            _extract(tmp / asset, asset, into, found.bins, name)
        except (tarfile.TarError, zipfile.BadZipFile, OSError) as err:
            raise DotError(f"Could not unpack {asset}: {err}") from err
        sources: list[Path] = []
        for binary in found.bins:
            src = _find(into, binary)
            if src is None:
                raise DotError(f"{binary} not found in {asset}")
            sources.append(src)
        dest.mkdir(parents=True, exist_ok=True)
        for binary, src in zip(found.bins, sources, strict=True):
            staged = dest / f".{binary}.new"
            try:
                shutil.copyfile(src, staged)
                staged.chmod(0o755)
                staged.replace(dest / binary)
            except OSError as err:
                staged.unlink(missing_ok=True)
                raise DotError(f"Could not install {dest / binary}") from err
    try:
        state_dir().mkdir(parents=True, exist_ok=True)
        (state_dir() / name).write_text(f"{tag}\n")
    except OSError:
        pass
    ui.info(f"Installed {name} {tag} to {dest}")
    return tag


def _resolved(item: Item) -> Resolved | str | None:
    spec = item.install.release if item.install else None
    if spec is None:
        return None
    return resolve(spec, (item.command,), *host())


def install_item(item: Item, *, force: bool = False) -> bool:
    """Install the item's release; a no-op when its first binary is on PATH."""
    found = _resolved(item)
    if found is None:
        ui.warn(f"{item.name} has no install.release in manifest.yaml")
        return False
    if isinstance(found, str):
        ui.warn(f"Cannot install {item.name}: {found}")
        return False
    if not force and shutil.which(found.bins[0], path=path_with_bin_dir()):
        return True
    try:
        fetch(item.name, found, bin_dir())
    except DotError as err:
        ui.warn(err.message)
        return False
    return True


def installed_tag(name: str) -> str | None:
    """The installed release tag, when dot knows it."""
    if name == "lumos" and (bin_dir() / "lumos.so").is_file():
        script = '(( BASH_VERSINFO[0] >= 5 )) && enable -f "$1" lumos 2>/dev/null && lumos status'
        for bash in ("/opt/homebrew/bin/bash", "/usr/local/bin/bash", shutil.which("bash")):
            if not bash or not os.access(bash, os.X_OK):
                continue
            result = proc.capture(
                [bash, "-c", script, "_", bin_dir() / "lumos.so"], check=False, stderr=True
            )
            words = result.stdout.split()
            if result.returncode == 0 and len(words) > 1 and words[0] == "lumos":
                return f"v{words[1].removeprefix('v')}"
    try:
        tag = (state_dir() / name).read_text().split("\n", 1)[0]
    except OSError:
        return None
    return tag or None


def upgrade_item(item: Item) -> None:
    """Fetch a newer release of an installed item; quiet when current or offline."""
    found = _resolved(item)
    if not isinstance(found, Resolved):
        return
    if not shutil.which(found.bins[0], path=path_with_bin_dir()):
        return
    try:
        tag = latest_tag(found.latest)
    except DotError:
        ui.warn(f"Skipping {item.name} update check (could not reach upstream)")
        return
    current = installed_tag(item.name)
    if current and current.removeprefix("v") == tag.removeprefix("v"):
        return
    try:
        tag = fetch(item.name, found, bin_dir())
    except DotError as err:
        ui.warn(err.message)
        return
    changes.RECORDER.note(f"updated {item.name} {current or 'unknown'} -> {tag}")


def upgrade_auto_items(manifest: Manifest) -> None:
    """Upgrade every installed item marked ``install.release.auto_update: true``."""
    for item in manifest.items.values():
        spec = item.install.release if item.install else None
        if spec is not None and spec.auto_update:
            upgrade_item(item)
