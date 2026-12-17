"""The fzf browser behind ``dot self aliases``: shell aliases and functions."""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

from dotcli.core import proc, ui
from dotcli.core.errors import DotError

_CLIPBOARDS = (["pbcopy"], ["wl-copy"], ["xclip", "-selection", "clipboard"])


def entries(root: Path) -> list[str]:
    """One line per alias or user-facing function, tab-separated: display, category,
    description, type, name, body. fzf shows the first field and searches 1, 2, 3, 6,
    so a query matches an alias's command even when its description does not."""
    fragments = sorted((root / "functions.d").glob("*.sh"))
    records = proc.output(
        [
            "awk",
            "-f",
            root / "scripts" / "descriptions.awk",
            "kind=fn",
            *fragments,
            "kind=alias",
            root / ".aliases",
        ]
    )
    lines: list[str] = []
    for record in records.splitlines():
        fields = record.split("\t")
        if fields[0] == "func" and len(fields) >= 5 and not fields[1].startswith("_"):
            _, name, category, desc, body = fields[:5]
            lines.append(f"{'func':<5} {name}\t{category}\t{desc}\tfunc\t{name}\t{body}")
        elif fields[0] == "alias" and len(fields) >= 5:
            _, name, desc, category, body = fields[:5]
            lines.append(f"{'alias':<5} {name}\t{category}\t{desc}\talias\t{name}\t{body}")
    return lines


def browse(root: Path, query: str) -> None:
    if not proc.which("fzf"):
        raise DotError("fzf required for interactive search")
    preview = f"""
        desc={{3}} cat={{2}} type={{4}} name={{5}}
        [ -n "$desc" ] && printf '%s\\n' "$desc"
        printf '%s · %s\\n' "$cat" "$type"
        printf '%s\\n' "────────────────────────────────────────"
        if [ "$type" = "alias" ]; then
            grep -m1 "^alias ${{name}}=" '{root}/.aliases'
        else
            awk "/^function[[:space:]]+${{name}}[(]/,/^}}\\$/{{print}}" '{root}'/functions.d/*.sh
        fi
    """
    with tempfile.NamedTemporaryFile("w", suffix=".tsv", delete=False) as handle:
        handle.write("".join(f"{line}\n" for line in entries(root)))
        listing = handle.name
    reload = (
        f"q={{q}}; if [ -z \"$q\" ]; then cat '{listing}'; else "
        f"fzf --filter=\"$q\" --delimiter='\t' --nth=1,2,3,6 < '{listing}'; fi"
    )
    try:
        result = subprocess.run(
            [
                "fzf",
                "--disabled",
                f"--query={query}",
                "--prompt= dotfiles > ",
                "--height=80%",
                "--reverse",
                "--delimiter=\t",
                "--with-nth=1",
                "--header= Shell shortcuts | ENTER: copy to clipboard | Ctrl-H: toggle preview",
                f"--preview={preview}",
                "--preview-window=right:70%:wrap",
                f"--bind=start:reload:{reload}",
                f"--bind=change:reload:{reload}",
                "--bind=ctrl-h:toggle-preview",
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            text=True,
            check=False,
        )
    finally:
        Path(listing).unlink(missing_ok=True)
    fields = result.stdout.rstrip("\n").split("\t")
    if len(fields) < 5:
        return
    name = fields[4]
    for clipboard in _CLIPBOARDS:
        if proc.which(clipboard[0]):
            subprocess.run(clipboard, input=name, text=True, check=False)
            ui.out(f"Copied to clipboard: {name}")
            return
    ui.out(name)
