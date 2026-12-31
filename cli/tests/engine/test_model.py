from __future__ import annotations

from pathlib import Path

import pytest

from dotcli.core.errors import DotError
from dotcli.engine import model
from tests.fixture_repo import MANIFEST, MODELS, TOMBSTONES


def write(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def load_error(loader: object, path: Path) -> str:
    with pytest.raises(DotError) as err:
        loader(path)  # type: ignore[operator]
    return err.value.message


def test_manifest_loads_items_in_file_order(tmp_path: Path) -> None:
    manifest = model.load_manifest(write(tmp_path, "manifest.yaml", MANIFEST))
    assert list(manifest.items)[:3] == ["jq", "ripgrep", "fzf"]
    rg = manifest.items["ripgrep"]
    assert rg.install is not None
    assert rg.install.packages == {"arch": "ripgrep"}
    assert rg.install.release is not None
    assert rg.install.release.repo == "BurntSushi/ripgrep"
    assert rg.command == "rg"
    assert manifest.items["jq"].command == "jq"


def test_item_kinds(tmp_path: Path) -> None:
    items = model.load_manifest(write(tmp_path, "manifest.yaml", MANIFEST)).items
    assert items["jq"].kind == "tool"
    assert items["btop"].kind == "config"
    assert items["neovim"].kind == "bundle"


def test_config_package_defaults_to_item_name(tmp_path: Path) -> None:
    items = model.load_manifest(write(tmp_path, "manifest.yaml", MANIFEST)).items
    assert items["neovim"].config_package == "nvim"
    assert items["hypr"].config_package == "hypr"


def test_release_fields(tmp_path: Path) -> None:
    text = """\
granted:
  description: AWS SSO
  install:
    release:
      repo: fwdcloudsec/granted
      asset: granted_{version}_{os}_{arch}.tar.gz
      sums: checksums.txt
      bin: [granted, assume]
      os: {linux: linux, darwin: darwin}
      arch: {x86_64: x86_64, aarch64: arm64}
      auto_update: true
kubectl:
  description: Kubernetes CLI
  install:
    release:
      latest: https://dl.k8s.io/release/stable.txt
      url: https://dl.k8s.io/release/{tag}/bin/{os}/{arch}/kubectl
      bin: kubectl
"""
    items = model.load_manifest(write(tmp_path, "manifest.yaml", text)).items
    granted = items["granted"].install
    assert granted is not None and granted.release is not None
    assert granted.release.bin == ("granted", "assume")
    assert granted.release.os == {"linux": "linux", "darwin": "darwin"}
    assert granted.release.arch == {"x86_64": "x86_64", "aarch64": "arm64"}
    assert granted.release.auto_update is True
    kubectl = items["kubectl"].install
    assert kubectl is not None and kubectl.release is not None
    assert kubectl.release.bin == ("kubectl",)
    assert kubectl.release.latest == "https://dl.k8s.io/release/stable.txt"
    assert kubectl.release.os == {}
    assert kubectl.release.auto_update is False


@pytest.mark.parametrize(
    ("text", "where"),
    [
        ("jq:\n  install: {arch: jq}\n", "jq.description"),
        ("jq:\n  description: x\n  install: {arch: [jq]}\n", "jq.install.arch"),
        ("jq:\n  description: x\n  instal: {arch: jq}\n", "jq.instal"),
        ("jq:\n  description: x\n  install: {pacman: jq}\n", "jq.install.pacman"),
        ("b:\n  description: x\n  config: {type: copy}\n", "b.config.type"),
        ("b:\n  description: x\n  config: {type: handler}\n", "b.config.handler"),
        ("b:\n  description: x\n  config: {type: stow, handler: f}\n", "b.config.handler"),
        ("m:\n  description: x\n  install: {arch: m}\n  requires: [linuxx]\n", "m.requires"),
        ("m:\n  description: x\n  install: {arch: m}\n  requires: linux\n", "m.requires"),
        ("m:\n  description: x\n  install: {check: 'opt:foo'}\n", "m.install.check"),
        ("m:\n  description: x\n", "m"),
        (
            "m:\n  description: x\n  install: {release: {repo: a/b, bin: 3}}\n",
            "m.install.release.bin",
        ),
        (
            "m:\n  description: x\n  install: {release: {repo: a/b, auto_update: yes please}}\n",
            "m.install.release.auto_update",
        ),
        ("m:\n  description: x\n  install: {arch: m}\n  post_install: hook\n", "m.post_install"),
        ("- jq\n", "top level"),
    ],
)
def test_manifest_schema_errors_name_file_and_key(tmp_path: Path, text: str, where: str) -> None:
    message = load_error(model.load_manifest, write(tmp_path, "manifest.yaml", text))
    assert "manifest.yaml" in message
    assert where in message


def test_manifest_reports_every_problem(tmp_path: Path) -> None:
    text = "a:\n  install: {arch: a}\nb:\n  description: x\n  config: {type: copy}\n"
    message = load_error(model.load_manifest, write(tmp_path, "manifest.yaml", text))
    assert "a.description" in message
    assert "b.config.type" in message


def test_yaml_syntax_error_names_file(tmp_path: Path) -> None:
    message = load_error(model.load_manifest, write(tmp_path, "manifest.yaml", "a: [b\n"))
    assert "manifest.yaml" in message


def test_missing_manifest_is_an_error(tmp_path: Path) -> None:
    assert "manifest.yaml" in load_error(model.load_manifest, tmp_path / "manifest.yaml")


def test_profile_fields(tmp_path: Path) -> None:
    text = """\
name: desk
description: Desktop
requires: [omarchy]
core_extras: [git-config]
items: [jq, rg]
ai: {default: claude}
mcp:
  enable: [context7]
  override:
    kubernetes: {command: kubernetes-mcp-server, args: [serve]}
models:
  plan:
    grok: {model: grok-4.7}
git: {name: Ada Lovelace, email: ada@example.com}
"""
    profile = model.load_profile(write(tmp_path, "profiles/desk.yaml", text))
    assert profile.name == "desk"
    assert profile.description == "Desktop"
    assert profile.requires == ("omarchy",)
    assert profile.core_extras == ("git-config",)
    assert profile.items == ("jq", "rg")
    assert profile.ai_default == "claude"
    assert profile.mcp is not None
    assert profile.mcp.enable == ("context7",)
    assert profile.mcp.override == {
        "kubernetes": {"command": "kubernetes-mcp-server", "args": ["serve"]}
    }
    assert profile.models["plan"]["grok"] == model.ModelEntry("grok-4.7", None, None)
    assert profile.git == model.GitIdentity("Ada Lovelace", "ada@example.com")


def test_profile_without_optional_blocks(tmp_path: Path) -> None:
    profile = model.load_profile(write(tmp_path, "profiles/bare.yaml", "name: bare\n"))
    assert profile.items == ()
    assert profile.ai_default is None
    assert profile.mcp is None
    assert profile.models == {}
    assert profile.git is None
    assert profile.description == ""


def test_profile_mcp_without_enable_keeps_roster_defaults(tmp_path: Path) -> None:
    text = "name: p\nmcp:\n  override:\n    kubernetes: {command: k}\n"
    profile = model.load_profile(write(tmp_path, "profiles/p.yaml", text))
    assert profile.mcp is not None
    assert profile.mcp.enable is None


@pytest.mark.parametrize(
    ("text", "where"),
    [
        ("name: p\nitems: jq\n", "items"),
        ("name: p\nitems: [jq, 3]\n", "items"),
        ("name: p\nai: {default: [claude]}\n", "ai.default"),
        ("name: p\nai: {fallback: claude}\n", "ai.fallback"),
        ("name: p\nmcp: [context7]\n", "mcp"),
        ("name: p\nmcp: {enable: context7}\n", "mcp.enable"),
        ("name: p\nmcp: {override: {k: {cmd: x}}}\n", "mcp.override.k.cmd"),
        ("name: p\nmodels: {plan: {gpt: {model: x}}}\n", "models.plan.gpt"),
        ("name: p\nmodels: {plan: {grok: {effort: high}}}\n", "models.plan.grok.model"),
        ("name: p\ngit: [ada]\n", "git"),
        ("name: p\ngit: {name: Ada}\n", "git.email"),
        ("name: p\ngit: {email: ada@example.com}\n", "git.name"),
        ("name: p\ngit: {name: Ada, email: a@b.c, key: k}\n", "git.key"),
        ("name: p\nrequires: [moon]\n", "requires"),
        ("name: p\nitem: [jq]\n", "item"),
        ("description: no name\n", "name"),
    ],
)
def test_profile_schema_errors_name_file_and_key(tmp_path: Path, text: str, where: str) -> None:
    message = load_error(model.load_profile, write(tmp_path, "profiles/p.yaml", text))
    assert "profiles/p.yaml" in message
    assert where in message


def test_tombstones(tmp_path: Path) -> None:
    stones = model.load_tombstones(write(tmp_path, "tombstones.yaml", TOMBSTONES))
    assert [t.id for t in stones] == ["blesh"]
    assert stones[0].description == "Retired ble.sh"
    assert stones[0].paths == (("xdg_config", "blesh"), ("home", ".blerc"))


def test_missing_tombstones_file_means_none(tmp_path: Path) -> None:
    assert model.load_tombstones(tmp_path / "tombstones.yaml") == ()


@pytest.mark.parametrize(
    ("text", "where"),
    [
        ("x:\n  xdg_config: [a]\n", "x.description"),
        ("x:\n  description: d\n  xdg_config: a\n", "x.xdg_config"),
        ("x:\n  description: d\n  opt: [a]\n", "x.opt"),
    ],
)
def test_tombstone_schema_errors(tmp_path: Path, text: str, where: str) -> None:
    message = load_error(model.load_tombstones, write(tmp_path, "tombstones.yaml", text))
    assert "tombstones.yaml" in message
    assert where in message


def test_models(tmp_path: Path) -> None:
    models = model.load_models(write(tmp_path, "ai/models.yaml", MODELS))
    assert models["plan"]["claude"] == model.ModelEntry("opus", "xhigh", None)
    assert models["plan"]["antigravity"] == model.ModelEntry("pro", "xhigh", "gemini-pro")
    assert models["small"]["grok"] == model.ModelEntry("grok-fast", None, None)
    topsoil = model.load_models(
        write(tmp_path, "ai/topsoil-models.yaml", "plan:\n  topsoil: {model: grok, effort: high}\n")
    )
    assert topsoil["plan"]["topsoil"] == model.ModelEntry("grok", "high", None)


@pytest.mark.parametrize(
    ("text", "where"),
    [
        ("plan:\n  gpt: {model: x}\n", "plan.gpt"),
        ("plan:\n  claude: {effort: high}\n", "plan.claude.model"),
        ("plan:\n  claude: {model: opus, speed: fast}\n", "plan.claude.speed"),
        ("plan: [claude]\n", "plan"),
    ],
)
def test_models_schema_errors(tmp_path: Path, text: str, where: str) -> None:
    message = load_error(model.load_models, write(tmp_path, "ai/models.yaml", text))
    assert "ai/models.yaml" in message
    assert where in message


def test_parse_release_reads_a_json_spec() -> None:
    spec = model.parse_release('{"repo": "o/r", "asset": "t.tgz", "arch": {"x86_64": "amd64"}}')
    assert (spec.repo, spec.asset, spec.arch) == ("o/r", "t.tgz", {"x86_64": "amd64"})


@pytest.mark.parametrize("text", ["[]", "{not json", '{"repo": "o/r", "colour": 1}'])
def test_parse_release_rejects_bad_specs(text: str) -> None:
    with pytest.raises(DotError):
        model.parse_release(text)
