from __future__ import annotations

from pathlib import Path

import pytest

from dotcli.engine import handlers
from dotcli.engine.check import check
from tests.fixture_repo import MANIFEST, PROFILES, make_repo

REPO_ROOT = Path(__file__).resolve().parents[3]


def with_profile(text: str) -> dict[str, str]:
    return {**PROFILES, "extra": text}


def test_fixture_repo_is_clean(tmp_path: Path) -> None:
    findings = check(make_repo(tmp_path))
    assert findings.errors == []


def test_unknown_profile_item(tmp_path: Path) -> None:
    root = make_repo(tmp_path, profiles=with_profile("name: extra\nitems: [jq, nope]\n"))
    assert any("profiles/extra.yaml" in e and "nope" in e for e in check(root).errors)


def test_profile_items_may_use_aliases(tmp_path: Path) -> None:
    root = make_repo(tmp_path, profiles=with_profile("name: extra\nitems: [rg, nvim, bpkg]\n"))
    assert check(root).errors == []


def test_unknown_core_extra(tmp_path: Path) -> None:
    root = make_repo(tmp_path, profiles=with_profile("name: extra\ncore_extras: [git-cfg]\n"))
    assert any("git-cfg" in e for e in check(root).errors)


def test_profile_name_must_match_its_file(tmp_path: Path) -> None:
    root = make_repo(tmp_path, profiles=with_profile("name: other\n"))
    assert any("profiles/extra.yaml" in e and "other" in e for e in check(root).errors)


def test_ai_default_must_be_a_listed_harness(tmp_path: Path) -> None:
    root = make_repo(
        tmp_path, profiles=with_profile("name: extra\nitems: [jq]\nai: {default: claude}\n")
    )
    assert any("ai.default" in e and "claude" in e for e in check(root).errors)
    root = make_repo(
        tmp_path / "b", profiles=with_profile("name: extra\nitems: [jq]\nai: {default: jq}\n")
    )
    assert any("ai.default" in e and "jq" in e for e in check(root).errors)


def test_mcp_names_must_be_in_the_roster(tmp_path: Path) -> None:
    text = "name: extra\nmcp:\n  enable: [context7, nosuch]\n  override:\n    gone: {command: x}\n"
    errors = check(make_repo(tmp_path, profiles=with_profile(text))).errors
    assert any("mcp.enable" in e and "nosuch" in e for e in errors)
    assert any("mcp.override" in e and "gone" in e for e in errors)


def test_handler_and_hook_functions_must_exist(tmp_path: Path) -> None:
    text = MANIFEST + (
        "extra:\n  description: x\n  config: {type: handler, handler: install_extra}\n"
        "  post_install: [after_extra]\n"
    )
    errors = check(make_repo(tmp_path, manifest=text)).errors
    assert any("install_extra" in e for e in errors)
    assert any("after_extra" in e for e in errors)


def test_python_handlers_are_consulted_first(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    text = MANIFEST + "extra:\n  description: x\n  config: {type: handler, handler: py_extra}\n"
    monkeypatch.setitem(handlers.PYTHON_HANDLERS, "py_extra", lambda: None)
    assert check(make_repo(tmp_path, manifest=text)).errors == []


def test_bash_function_definitions_are_found(tmp_path: Path) -> None:
    root = make_repo(tmp_path)
    assert handlers.bash_functions(root) >= {
        "install_hypr_config",
        "install_ai_claude",
        "install_ai_grok",
        "install_neovim_extras",
        "generate_mcp_configs",
    }


@pytest.mark.parametrize("name", ["a/b", "..", ".", "x..y", "", "a\\b"])
def test_tombstone_names_are_single_segments(tmp_path: Path, name: str) -> None:
    text = f"bad:\n  description: d\n  xdg_config: ['{name}']\n"
    errors = check(make_repo(tmp_path, tombstones=text)).errors
    assert any("tombstones.yaml" in e and "bad" in e for e in errors)


def test_dotfile_tombstone_names_are_fine(tmp_path: Path) -> None:
    text = "ok:\n  description: d\n  home: [.zshrc, .oh-my-zsh]\n"
    assert check(make_repo(tmp_path, tombstones=text)).errors == []


def test_schema_problems_in_every_file_are_listed(tmp_path: Path) -> None:
    root = make_repo(
        tmp_path,
        manifest=MANIFEST + "bad:\n  install: {arch: x}\n",
        tombstones="t:\n  xdg_config: [a]\n",
        models="plan:\n  gpt: {model: x}\n",
        profiles=with_profile("name: extra\nitems: jq\n"),
    )
    errors = check(root).errors
    assert any("manifest.yaml" in e and "bad.description" in e for e in errors)
    assert any("tombstones.yaml" in e and "t.description" in e for e in errors)
    assert any("ai/models.yaml" in e and "plan.gpt" in e for e in errors)
    assert any("profiles/extra.yaml" in e and "items" in e for e in errors)


def test_missing_install_method_for_the_profile_host_is_a_warning(tmp_path: Path) -> None:
    text = "name: extra\nrequires: [wsl]\nitems: [jq, ripgrep, mise, ghost, neovim, fzf]\n"
    findings = check(make_repo(tmp_path, profiles=with_profile(text)))
    assert findings.errors == []
    flagged = [w for w in findings.warnings if "profiles/extra.yaml" in w]
    assert len(flagged) == 1
    assert "ghost" in flagged[0]


def test_release_without_the_profile_os_is_not_a_method(tmp_path: Path) -> None:
    text = "name: extra\nrequires: [darwin]\nitems: [ripgrep, mold]\n"
    findings = check(make_repo(tmp_path, profiles=with_profile(text)))
    flagged = [w for w in findings.warnings if "profiles/extra.yaml" in w]
    assert len(flagged) == 1
    assert "ripgrep" in flagged[0]


def test_the_real_repo_has_no_errors() -> None:
    findings = check(REPO_ROOT)
    assert findings.errors == []
