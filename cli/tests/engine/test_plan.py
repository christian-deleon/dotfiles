from __future__ import annotations

from pathlib import Path

import pytest

from dotcli.engine import model
from dotcli.engine.host import Host
from dotcli.engine.model import Item, Manifest
from dotcli.engine.plan import Method, Plan, Status, build_plan, item_present, resolve
from tests.fixture_repo import make_repo

ARCH = Host(facts={"linux": True, "omarchy": True, "hyprland": True}, pkg_manager="arch")
APT = Host(facts={"linux": True, "wsl": True}, pkg_manager="apt")
BREW = Host(facts={"darwin": True}, pkg_manager="brew")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return make_repo(tmp_path / "dotfiles")


@pytest.fixture
def manifest(repo: Path) -> Manifest:
    return model.load_manifest(repo / "manifest.yaml")


def absent(_item: Item) -> bool:
    return False


def plan(
    repo: Path,
    manifest: Manifest,
    names: list[str],
    host: Host = ARCH,
    profile: model.Profile | None = None,
) -> Plan:
    return build_plan(manifest, names, host=host, root=repo, profile=profile, present=absent)


def step_names(result: Plan) -> list[str]:
    return [step.item.name for step in result.steps]


def test_resolve_prefers_the_item_key(manifest: Manifest) -> None:
    assert resolve(manifest, "jq") == "jq"


def test_resolve_install_command_alias(manifest: Manifest) -> None:
    assert resolve(manifest, "rg") == "ripgrep"


def test_resolve_config_package_alias(manifest: Manifest) -> None:
    assert resolve(manifest, "bpkg") == "btop"


def test_resolve_unknown(manifest: Manifest) -> None:
    assert resolve(manifest, "nope") is None


def test_resolve_takes_the_first_alias_in_manifest_order(tmp_path: Path) -> None:
    text = """\
zz:
  description: first
  install: {arch: a, command: dup}
aa:
  description: second
  install: {arch: b, command: dup}
"""
    (tmp_path / "manifest.yaml").write_text(text)
    assert resolve(model.load_manifest(tmp_path / "manifest.yaml"), "dup") == "zz"


def test_plan_dedups_by_canonical_name_keeping_first_input(repo: Path, manifest: Manifest) -> None:
    result = plan(repo, manifest, ["rg", "jq", "ripgrep", "nvim", "neovim", "jq"])
    assert step_names(result) == ["ripgrep", "jq", "neovim"]
    assert [step.input for step in result.steps] == ["rg", "jq", "nvim"]


def test_unknown_names_are_kept_in_order_with_repeats(repo: Path, manifest: Manifest) -> None:
    result = plan(repo, manifest, ["nope", "jq", "gone", "nope"])
    assert result.unknown == ("nope", "gone", "nope")
    assert step_names(result) == ["jq"]
    assert result.failed


@pytest.mark.parametrize(
    ("host", "name", "method", "package"),
    [
        (ARCH, "jq", Method.PACKAGE, "jq"),
        (APT, "jq", Method.PACKAGE, "jq"),
        (BREW, "jq", Method.PACKAGE, "jq"),
        (ARCH, "ripgrep", Method.PACKAGE, "ripgrep"),
        (APT, "ripgrep", Method.RELEASE, None),
        (BREW, "fzf", Method.PACKAGE, "fzf"),
        (ARCH, "fzf", Method.RELEASE, None),
        (ARCH, "mise", Method.PACKAGE, "mise"),
        (APT, "mise", Method.SCRIPT, None),
        (APT, "mold", Method.PACKAGE, "mold"),
        (ARCH, "ghost", None, None),
        (BREW, "mold", None, None),
    ],
)
def test_install_method_priority(
    repo: Path,
    manifest: Manifest,
    host: Host,
    name: str,
    method: Method | None,
    package: str | None,
) -> None:
    (step,) = plan(repo, manifest, [name], host=host, profile=None).steps
    assert step.install is not None
    assert step.install.method == method
    assert step.install.package == package


def test_dnf_package_is_used_on_dnf(repo: Path, manifest: Manifest) -> None:
    dnf = Host(facts={"linux": True, "amazonlinux": True}, pkg_manager="dnf")
    (step,) = plan(repo, manifest, ["jq"], host=dnf).steps
    assert step.install is not None
    assert step.install.method == Method.PACKAGE


def test_release_falls_back_to_its_script(repo: Path, manifest: Manifest) -> None:
    (fzf,) = plan(repo, manifest, ["fzf"], host=ARCH).steps
    assert fzf.install is not None
    assert fzf.install.method == Method.RELEASE
    assert fzf.install.script == repo / "scripts" / "tools" / "install-fzf.sh"
    (rg,) = plan(repo, manifest, ["ripgrep"], host=APT).steps
    assert rg.install is not None
    assert rg.install.script is None


def test_script_method_names_the_script(repo: Path, manifest: Manifest) -> None:
    (step,) = plan(repo, manifest, ["mise"], host=APT).steps
    assert step.install is not None
    assert step.install.script == repo / "scripts" / "tools" / "install-mise.sh"


def test_config_only_item_has_no_install(repo: Path, manifest: Manifest) -> None:
    (step,) = plan(repo, manifest, ["btop"]).steps
    assert step.install is None
    assert step.present is None
    assert step.item.kind == "config"


def test_requires_gate(repo: Path, manifest: Manifest) -> None:
    result = plan(repo, manifest, ["hypr", "mold"], host=BREW)
    assert [step.status for step in result.steps] == [Status.SKIPPED, Status.SKIPPED]
    assert all(step.present is None for step in result.steps)
    assert not result.failed
    result = plan(repo, manifest, ["hypr", "mold"], host=ARCH)
    assert [step.status for step in result.steps] == [Status.READY, Status.READY]


def test_harness_outside_the_profile_is_refused(repo: Path, manifest: Manifest) -> None:
    profile = model.Profile(name="p", items=("jq", "claude"))
    result = plan(repo, manifest, ["claude", "grok", "jq"], profile=profile)
    assert [step.status for step in result.steps] == [Status.READY, Status.REFUSED, Status.READY]
    assert result.failed


def test_harness_allow_list_compares_the_raw_profile_names(repo: Path, manifest: Manifest) -> None:
    profile = model.Profile(name="p", items=("jq",))
    (step,) = plan(repo, manifest, ["claude"], profile=profile).steps
    assert step.status == Status.REFUSED


def test_without_a_profile_every_harness_is_allowed(repo: Path, manifest: Manifest) -> None:
    result = plan(repo, manifest, ["claude", "grok"])
    assert [step.status for step in result.steps] == [Status.READY, Status.READY]
    assert not result.failed


def test_requires_gate_comes_before_the_harness_gate(tmp_path: Path) -> None:
    text = "grok:\n  description: g\n  install: {arch: grok}\n  requires: [darwin]\n"
    (tmp_path / "manifest.yaml").write_text(text)
    manifest = model.load_manifest(tmp_path / "manifest.yaml")
    profile = model.Profile(name="p", items=())
    (step,) = plan(tmp_path, manifest, ["grok"], profile=profile).steps
    assert step.status == Status.SKIPPED


def test_post_install_hooks_dedup_by_name_in_item_order(repo: Path, manifest: Manifest) -> None:
    result = plan(repo, manifest, ["neovim", "claude", "grok"])
    assert [(h.name, h.item) for h in result.hooks] == [
        ("install_neovim_extras", "neovim"),
        ("generate_mcp_configs", "claude"),
    ]


def test_hooks_of_skipped_and_refused_items_do_not_run(repo: Path, manifest: Manifest) -> None:
    profile = model.Profile(name="p", items=("grok",))
    result = plan(repo, manifest, ["claude", "grok"], profile=profile)
    assert [(h.name, h.item) for h in result.hooks] == [("generate_mcp_configs", "grok")]
    profile = model.Profile(name="p", items=())
    assert plan(repo, manifest, ["claude", "grok"], profile=profile).hooks == ()


def test_hook_that_already_ran_as_a_handler_is_dropped(tmp_path: Path) -> None:
    text = """\
a:
  description: a
  config: {type: handler, handler: setup_a}
b:
  description: b
  install: {arch: b}
  post_install: [setup_a, after_b]
"""
    (tmp_path / "manifest.yaml").write_text(text)
    manifest = model.load_manifest(tmp_path / "manifest.yaml")
    result = plan(tmp_path, manifest, ["b", "a"])
    assert [h.name for h in result.hooks] == ["after_b"]


def test_presence_probe_is_used_for_ready_install_items(repo: Path, manifest: Manifest) -> None:
    def present(item: Item) -> bool:
        return item.name == "jq"

    result = build_plan(
        manifest, ["jq", "fzf", "btop", "hypr"], host=BREW, root=repo, profile=None, present=present
    )
    assert [step.present for step in result.steps] == [True, False, None, None]


@pytest.fixture
def isolated_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    monkeypatch.setenv("DOTFILES_BIN_DIR", str(tmp_path / "bin"))
    for var in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME"):
        monkeypatch.delenv(var, raising=False)
    return home


def tool(command: str | None = None, check: str | None = None) -> Item:
    return Item(name="t", description="t", install=model.Install(command=command, check=check))


def test_item_present_finds_the_command_in_the_release_bin_dir(
    isolated_env: Path, tmp_path: Path
) -> None:
    assert not item_present(tool("lumos.so"))
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    exe = bin_dir / "lumos.so"
    exe.write_text("")
    exe.chmod(0o755)
    assert item_present(tool("lumos.so"))


def test_item_present_default_command_is_the_item_name(isolated_env: Path, tmp_path: Path) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "t").write_text("")
    (bin_dir / "t").chmod(0o755)
    assert item_present(tool())


@pytest.mark.parametrize(
    ("check", "rel", "env"),
    [
        ("home:.foo/bar", ".foo/bar", None),
        ("xdg_config:app/x", ".config/app/x", None),
        ("xdg_data:app", ".local/share/app", None),
        ("xdg_state:app", ".local/state/app", None),
        ("xdg_cache:app", ".cache/app", None),
        ("xdg_config:app", "cfg/app", "XDG_CONFIG_HOME"),
    ],
)
def test_item_present_check_path(
    isolated_env: Path, monkeypatch: pytest.MonkeyPatch, check: str, rel: str, env: str | None
) -> None:
    if env:
        monkeypatch.setenv(env, str(isolated_env / "cfg"))
    assert not item_present(tool(check=check))
    target = isolated_env / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("")
    assert item_present(tool(check=check))
