from __future__ import annotations

import hashlib
import io
import tarfile
import zipfile
from collections.abc import Callable
from pathlib import Path

import pytest

from dotcli.core import changes, net
from dotcli.core.errors import DotError
from dotcli.engine import release
from dotcli.engine.model import Install, Item, Manifest, Release


def spec(**kwargs: object) -> Release:
    return Release(**kwargs)  # type: ignore[arg-type]


# ─── Resolving a spec ─────────────────────────────────────────────────────────


def test_resolve_defaults_to_linux_and_github() -> None:
    found = release.resolve(spec(repo="o/r", asset="r-{os}-{arch}.tgz"), ("r",), "linux", "x86_64")
    assert found == release.Resolved(
        latest="https://github.com/o/r/releases/latest",
        url="https://github.com/o/r/releases/download/{tag}/r-linux-x86_64.tgz",
        sums="",
        bins=("r",),
    )


def test_resolve_maps_os_and_arch_into_templates() -> None:
    found = release.resolve(
        spec(
            repo="o/r",
            asset="r_{version}_{os}_{arch}.tar.gz",
            sums="r_{version}_{os}_sums.txt",
            os={"linux": "Linux", "darwin": "Darwin"},
            arch={"x86_64": "amd64", "aarch64": "arm64"},
            bin=("a", "b"),
        ),
        ("ignored",),
        "darwin",
        "aarch64",
    )
    assert isinstance(found, release.Resolved)
    assert found.url.endswith("/{tag}/r_{version}_Darwin_arm64.tar.gz")
    assert found.sums == "r_{version}_Darwin_sums.txt"
    assert found.bins == ("a", "b")


@pytest.mark.parametrize(
    ("given", "os_", "arch", "reason"),
    [
        (spec(repo="o/r", asset="x"), "darwin", "x86_64", "no release for darwin"),
        (
            spec(repo="o/r", asset="x", arch={"x86_64": "amd64"}),
            "linux",
            "aarch64",
            "no release for linux/aarch64",
        ),
        (
            spec(latest="https://x/latest"),
            "linux",
            "x86_64",
            "release needs repo, or latest and url",
        ),
    ],
)
def test_resolve_reports_why_it_cannot(given: Release, os_: str, arch: str, reason: str) -> None:
    assert release.resolve(given, ("r",), os_, arch) == reason


def test_resolve_uses_latest_and_url_without_repo() -> None:
    found = release.resolve(
        spec(latest="https://g/latest", url="https://g/dl/{tag}/cli-{version}-{os}-{arch}"),
        ("gt",),
        "linux",
        "x86_64",
    )
    assert isinstance(found, release.Resolved)
    assert found.latest == "https://g/latest"
    assert found.url == "https://g/dl/{tag}/cli-{version}-linux-x86_64"


def test_fill_is_literal() -> None:
    assert release.fill("{a}-{a}-{b}", a="&\\1", b="*") == "&\\1-&\\1-*"


# ─── Latest tag ───────────────────────────────────────────────────────────────


def answers(table: dict[str, net.Response]) -> Callable[..., net.Response]:
    def probe(url: str, timeout: float = 30) -> net.Response:
        if url not in table:
            raise OSError(f"unreachable {url}")
        return table[url]

    return probe


def test_latest_tag_from_a_redirect(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        net,
        "probe",
        answers(
            {
                "https://github.com/o/r/releases/latest": net.Response(
                    302, "https://github.com/o/r/releases/tag/v1.2.3/", ""
                )
            }
        ),
    )
    assert release.latest_tag("https://github.com/o/r/releases/latest") == "v1.2.3"


def test_latest_tag_follows_other_redirects(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        net,
        "probe",
        answers(
            {
                "https://a/latest": net.Response(301, "https://cdn/latest", ""),
                "https://cdn/latest": net.Response(200, "", "0.18.2\nmore\n"),
            }
        ),
    )
    assert release.latest_tag("https://a/latest") == "0.18.2"


def test_latest_tag_gives_up_after_five_hops(monkeypatch: pytest.MonkeyPatch) -> None:
    def loop(url: str, timeout: float = 30) -> net.Response:
        return net.Response(302, url + "x", "")

    monkeypatch.setattr(net, "probe", loop)
    with pytest.raises(DotError, match="No release tag found"):
        release.latest_tag("https://a/l")


@pytest.mark.parametrize("body", ["", "latest", "bad tag!"])
def test_latest_tag_rejects_bodies_that_are_not_tags(
    monkeypatch: pytest.MonkeyPatch, body: str
) -> None:
    monkeypatch.setattr(net, "probe", answers({"https://a/l": net.Response(200, "", body)}))
    with pytest.raises(DotError, match="No release tag found"):
        release.latest_tag("https://a/l")


def test_latest_tag_reports_http_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(net, "probe", answers({"https://a/l": net.Response(404, "", "")}))
    with pytest.raises(DotError, match="answered HTTP 404"):
        release.latest_tag("https://a/l")
    with pytest.raises(DotError, match="Could not reach"):
        release.latest_tag("https://b/l")


# ─── Checksums ────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("aaa  other.tgz\nbbb  tool.tgz\n", "bbb"),
        ("ccc *tool.tgz\n", "ccc"),
        ("ddd  ./tool.tgz\n", "ddd"),
        ("eee\n", "eee"),
        ("fff  other.tgz\n", None),
        ("aaa\nbbb\n", None),
    ],
)
def test_expected_sum(text: str, expected: str | None) -> None:
    assert release.expected_sum(text, "tool.tgz") == expected


# ─── Downloading and installing ───────────────────────────────────────────────


def tar_gz(members: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


def zip_bytes(members: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    return buffer.getvalue()


class Server:
    """Fake release host: a latest redirect and downloadable files."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, tag: str = "v2.0.0") -> None:
        self.tag = tag
        self.files: dict[str, bytes] = {}
        self.downloads: list[str] = []
        monkeypatch.setattr(net, "probe", self.probe)
        monkeypatch.setattr(net, "download", self.download)

    def probe(self, url: str, timeout: float = 30) -> net.Response:
        return net.Response(302, f"https://github.com/o/r/releases/tag/{self.tag}", "")

    def download(self, url: str, dest: Path, **kwargs: object) -> None:
        self.downloads.append(url)
        if url not in self.files:
            raise OSError(f"404 {url}")
        dest.write_bytes(self.files[url])


@pytest.fixture
def bins(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    directory = tmp_path / "bin"
    monkeypatch.setenv("DOTFILES_BIN_DIR", str(directory))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setattr(release, "host", lambda: ("linux", "x86_64"))
    return directory


DL = "https://github.com/o/r/releases/download/v2.0.0"


@pytest.mark.parametrize(
    ("member", "maker", "asset"),
    [
        ("tool", tar_gz, "tool.tar.gz"),
        ("tool-2.0.0/tool", tar_gz, "tool.tgz"),
        ("bin/tool", tar_gz, "tool.tar.gz"),
        ("pkg/bin/tool", zip_bytes, "tool.zip"),
    ],
)
def test_install_finds_the_binary_in_archives(
    bins: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    member: str,
    maker: Callable[[dict[str, bytes]], bytes],
    asset: str,
) -> None:
    server = Server(monkeypatch)
    server.files[f"{DL}/{asset}"] = maker({member: b"#!/bin/sh\necho hi\n", "README": b"x"})
    item = Item("tool", "Tool", Install(release=spec(repo="o/r", asset=asset)))
    assert release.install_item(item)
    installed = bins / "tool"
    assert installed.read_bytes() == b"#!/bin/sh\necho hi\n"
    assert installed.stat().st_mode & 0o777 == 0o755
    assert (tmp_path / "state" / "dotfiles" / "releases" / "tool").read_text() == "v2.0.0\n"


def test_install_a_bare_binary_under_its_bin_name(
    bins: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PATH", str(bins / "empty"))
    server = Server(monkeypatch, tag="v0.5.0")
    server.files["https://g/dl/v0.5.0/cli-0.5.0-linux-x86_64"] = b"ELF"
    item = Item(
        "gitea-cli",
        "Gitea",
        Install(
            command="gt",
            release=spec(
                latest="https://g/latest", url="https://g/dl/{tag}/cli-{version}-{os}-{arch}"
            ),
        ),
    )
    assert release.install_item(item)
    assert (bins / "gt").read_bytes() == b"ELF"


def test_install_checks_the_checksum(bins: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    server = Server(monkeypatch)
    data = tar_gz({"tool": b"x"})
    server.files[f"{DL}/tool.tgz"] = data
    good = hashlib.sha256(data).hexdigest()
    server.files[f"{DL}/sums.txt"] = f"{good}  tool.tgz\n".encode()
    item = Item("tool", "T", Install(release=spec(repo="o/r", asset="tool.tgz", sums="sums.txt")))
    assert release.install_item(item)

    (bins / "tool").unlink()
    server.files[f"{DL}/sums.txt"] = b"0000  tool.tgz\n"
    assert not release.install_item(item)
    assert not (bins / "tool").exists()


def test_install_reports_a_missing_binary(
    bins: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    server = Server(monkeypatch)
    server.files[f"{DL}/tool.tgz"] = tar_gz({"other": b"x"})
    item = Item("tool", "T", Install(release=spec(repo="o/r", asset="tool.tgz")))
    assert not release.install_item(item)
    assert "tool not found in tool.tgz" in capsys.readouterr().err


def test_install_skips_a_binary_already_on_path(
    bins: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    server = Server(monkeypatch)
    bins.mkdir()
    (bins / "tool").write_text("")
    (bins / "tool").chmod(0o755)
    item = Item("tool", "T", Install(release=spec(repo="o/r", asset="tool.tgz")))
    assert release.install_item(item)
    assert server.downloads == []


def test_install_refuses_an_unsupported_host(
    bins: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(release, "host", lambda: ("darwin", "aarch64"))
    item = Item("tool", "T", Install(release=spec(repo="o/r", asset="tool.tgz")))
    assert not release.install_item(item)
    assert "Cannot install tool: no release for darwin" in capsys.readouterr().err


# ─── Upgrades ─────────────────────────────────────────────────────────────────


def auto_item() -> Item:
    return Item("tool", "T", Install(release=spec(repo="o/r", asset="tool.tgz", auto_update=True)))


def test_upgrade_fetches_a_newer_tag(bins: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    server = Server(monkeypatch)
    server.files[f"{DL}/tool.tgz"] = tar_gz({"tool": b"new"})
    bins.mkdir()
    (bins / "tool").write_text("old")
    (bins / "tool").chmod(0o755)
    state = release.state_dir()
    state.mkdir(parents=True)
    (state / "tool").write_text("v1.0.0\n")
    release.upgrade_auto_items(Manifest({"tool": auto_item()}))
    assert (bins / "tool").read_text() == "new"
    assert changes.RECORDER.entries == ["updated tool v1.0.0 -> v2.0.0"]


def test_upgrade_leaves_a_current_install(bins: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    server = Server(monkeypatch)
    bins.mkdir()
    (bins / "tool").write_text("old")
    (bins / "tool").chmod(0o755)
    state = release.state_dir()
    state.mkdir(parents=True)
    (state / "tool").write_text("2.0.0\n")
    release.upgrade_auto_items(Manifest({"tool": auto_item()}))
    assert server.downloads == []
    assert changes.RECORDER.entries == []


def test_upgrade_skips_what_is_not_installed(bins: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    server = Server(monkeypatch)
    release.upgrade_auto_items(Manifest({"tool": auto_item()}))
    assert server.downloads == []


def test_upgrade_warns_when_offline(
    bins: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def offline(url: str, timeout: float = 30) -> net.Response:
        raise OSError("down")

    monkeypatch.setattr(net, "probe", offline)
    bins.mkdir()
    (bins / "tool").write_text("old")
    (bins / "tool").chmod(0o755)
    release.upgrade_auto_items(Manifest({"tool": auto_item()}))
    assert "Skipping tool update check" in capsys.readouterr().err
