from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml

from dotcli.core.errors import DotError
from dotcli.recall import config
from tests.recall.conftest import Configure


def test_load_reads_the_private_file(configure: Configure) -> None:
    source = configure(
        text="checkout: ~/code/widget\nrepos: [acme/widget]\nfolders: [~/old/widget]\n"
    )
    assert source.checkout == Path.home() / "code/widget"
    assert source.repos == ("acme/widget",)
    assert source.folders == (Path.home() / "code/widget", Path.home() / "old/widget")


@pytest.mark.parametrize(
    ("text", "why"),
    [
        ("repos: [acme/widget]\n", "checkout"),
        ("checkout: ~/code/widget\nrepos: [widget]\n", "owner/repo"),
        ("checkout: ~/code/widget\nrepos: [acme/widget, other/widget]\n", "same name"),
        ("checkout: ~/code/widget\nrepo: [acme/widget]\n", "unknown"),
        ("checkout: /\nrepos: [acme/widget]\n", "too wide"),
        ("checkout: code/widget\nrepos: [acme/widget]\n", "full path"),
        ("checkout: ~nobody-here/x\nrepos: [acme/widget]\n", "full path"),
        ("checkout: ~/code/widget\nrepos: [acme/widget]\nfolders: ['']\n", "full path"),
        ("- nope\n", "mapping"),
        ("checkout: [\n", "recall.yaml"),
    ],
)
def test_load_refuses_a_broken_file(configure: Configure, text: str, why: str) -> None:
    with pytest.raises(DotError, match=why):
        configure(text=text)


def test_covers_the_folder_its_subfolders_and_its_worktrees_only(configure: Configure) -> None:
    source = configure()
    home = str(Path.home())
    assert source.covers(f"{home}/code/widget")
    assert source.covers(f"{home}/code/widget/main/src")
    assert source.covers(f"{home}/code/widget.worktrees/amber-fox")
    assert not source.covers(f"{home}/code/widget-client-secret")
    assert not source.covers(f"{home}/code")
    assert not source.covers("")


def test_here_picks_the_project_whose_folder_holds_the_caller(configure: Configure) -> None:
    configure("widget")
    configure("gadget")
    assert config.here(None, Path.home() / "code/gadget/src").name == "gadget"
    assert config.here("widget", Path.home()).name == "widget"
    with pytest.raises(DotError, match="dot recall init"):
        config.here(None, Path.home())


def test_here_prefers_the_deepest_folder(configure: Configure) -> None:
    configure("outer", "checkout: ~/code\nrepos: [acme/outer]\n")
    configure("widget")
    assert config.here(None, Path.home() / "code/widget").name == "widget"


def test_a_project_without_its_checkout_is_not_on_this_machine(configure: Configure) -> None:
    configure("widget")
    configure("gadget")
    shutil.rmtree(Path.home() / "code/gadget")
    assert [s.name for s in config.every()] == ["widget"]


def test_one_broken_file_does_not_hide_the_other_projects(
    configure: Configure, capsys: pytest.CaptureFixture[str]
) -> None:
    configure("widget")
    with pytest.raises(DotError):
        configure("gadget", "repos: 3\n")
    assert [s.name for s in config.every()] == ["widget"]
    assert "gadget" in capsys.readouterr().err


@pytest.mark.parametrize(
    "text",
    [
        "a: 1\n# end\n",
        "a: 1\nkeep: []  # none yet\n",
        "keep: [x/y]\na: 1\n",
        "keep: # why\n    - x/y\na: 1\n",
        "keep:\n- x/y\na: 1",
    ],
)
def test_extend_adds_to_a_list_however_it_is_written(text: str) -> None:
    before = yaml.safe_load(text)
    after = config.extend(text, "keep", ["~/one", "two #2"])
    expected = [*before.get("keep", []), "~/one", "two #2"]
    assert yaml.safe_load(after) == {**before, "keep": expected}
    assert after.count("#") == text.count("#") + 1
