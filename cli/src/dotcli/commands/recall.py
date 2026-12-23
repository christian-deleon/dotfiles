"""``dot recall``: search a project's issues, conversations, commits and docs by meaning."""

from __future__ import annotations

import dataclasses
import re
import subprocess
import sys
import textwrap
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

import click

from dotcli.core.errors import FAILURE, DotError, Exit
from dotcli.main import DotGroup

if TYPE_CHECKING:
    from dotcli.recall.config import Source
    from dotcli.recall.search import Hit

_KINDS = ("tickets", "talks", "commits", "docs", "notes", "code")
_STALE = 86400
_LISTED = 12
_SHOWN = 8
_BROWSED = 200
_SPEAKERS = {
    "You": "you said",
    "Agent": "agent said",
    "Automated": "automated message",
    "Summary": "session summary",
}

_project = click.option(
    "-p", "--project", metavar="NAME", help="Another project than the current folder's."
)
_json = click.option("--json", "as_json", is_flag=True, help="Print JSON.")


@click.group(cls=DotGroup, invoke_without_command=True)
@click.pass_context
def group(ctx: click.Context) -> None:
    """Search everything recorded about this project by meaning: issues and merge requests
    with their comments, conversations held with every agent harness, commits, docs and code.

    With no subcommand, a terminal gets the interactive search.

    Each project has an index of its own, chosen by the current folder. It covers the
    projects dot recall init has added, and a timer
    refreshes them every 15 minutes. See docs/recall.md.
    """
    from dotcli.core import ui

    if ctx.invoked_subcommand is not None:
        return
    if ui.interactive():
        ctx.invoke(search)
    else:
        click.echo(ctx.get_help())


class Day(click.ParamType[str]):
    name = "YYYY-MM-DD"

    def convert(self, value: Any, param: click.Parameter | None, ctx: click.Context | None) -> str:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(value)):
            self.fail(f"{value!r} is not a YYYY-MM-DD date", param, ctx)
        return str(value)


def _source(project: str | None) -> Source:
    from dotcli.recall import config

    return config.here(project, Path.cwd())


def _age(source: Source) -> str:
    from dotcli.recall import export

    when = export.refreshed(source)
    if when is None:
        return "never"
    minutes = int((time.time() - when) / 60)
    if minutes < 120:
        return f"{minutes} min ago"
    return f"{minutes // 60} h ago" if minutes < 2880 else f"{minutes // 1440} days ago"


def _warn_if_stale(source: Source) -> None:
    from dotcli.core import ui
    from dotcli.recall import export

    when = export.refreshed(source)
    if when is None or time.time() - when > _STALE:
        ui.warn(f"the {source.name} index was last refreshed {_age(source)} (dot recall refresh)")


def _style(text: str, **style: bool) -> str:
    return click.style(text, **style) if sys.stdout.isatty() else text  # type: ignore[arg-type]


def _excerpt(snippet: str) -> str:
    """The snippet's own words, without QMD's line numbers and the entry's front matter."""
    text = re.sub(r"(?m)^(?:\d+: ?)?@@.*$|^\d+: ?", "", snippet)
    text = re.sub(r"(?m)^---.*$|^qmd:$|^  metadata:$|^    \w+: .*$|^# .*$", "", text)
    return textwrap.shorten(text, 220, placeholder=" …")


def _title(hit: Hit) -> str:
    return hit.path.removeprefix("code/") if hit.kind == "code" else hit.title


def _row(source: Source, hit: Hit) -> str:
    """One line of the interactive search: the file, the line in it, and what fzf shows."""
    meta = hit.meta
    kind = click.style(f"{meta.get('kind') or 'code':<13}", fg="cyan")
    state = f"{meta.get('state') or meta.get('harness') or '':<12}"
    excerpt = click.style(_excerpt(hit.snippet), dim=True)
    shown = f"{meta.get('date') or '':<10}  {kind} {state} {_title(hit)}  {excerpt}"
    return f"{source.corpus / hit.path}\t{hit.line}\t{shown.replace('\t', ' ')}"


def _show(source: Source, hit: Hit) -> None:
    from dotcli.core import ui
    from dotcli.recall import search

    meta = hit.meta
    who = None
    if hit.kind == "talks":
        who = _SPEAKERS.get(search.speaker(source, hit.path, hit.line) or "")
    elif meta.get("part") and meta.get("by"):
        who = f"{meta['part']} posted as {meta['by']}"
    facts = [
        meta.get("date"),
        meta.get("kind") or "code",
        meta.get("state"),
        who,
        meta.get("harness"),
        meta.get("milestone"),
    ]
    ui.out(_style(_title(hit)[:120], bold=True))
    ui.out(f"  {' · '.join(str(f) for f in facts if f)}")
    if excerpt := _excerpt(hit.snippet):
        ui.out(f"  {excerpt}")
    ui.out(_style(f"  {source.corpus / hit.path}:{hit.line}", dim=True))
    ui.out()


@group.command()
@click.argument("question", nargs=-1)
@click.option(
    "-c",
    "--kind",
    "kinds",
    multiple=True,
    type=click.Choice(_KINDS),
    help="Only this kind; repeatable. Code is searched only when named here.",
)
@click.option(
    "-n",
    "limit",
    type=click.IntRange(min=1),
    help=f"How many results, at any length; {_SHOWN}, or {_BROWSED} when browsing.",
)
@click.option("--open", "only_open", is_flag=True, help="Only open tickets.")
@click.option("--mine", is_flag=True, help="Only exchanges with a prompt you typed.")
@click.option("--since", type=Day(), help="Only what is dated this day or later.")
@click.option("--before", type=Day(), help="Only what is dated this day or earlier.")
@_project
@_json
@click.option("--rows", is_flag=True, hidden=True, help="Print the interactive search's rows.")
@click.pass_context
def search(
    ctx: click.Context,
    question: tuple[str, ...],
    kinds: tuple[str, ...],
    limit: int | None,
    only_open: bool,
    mine: bool,
    since: str | None,
    before: str | None,
    project: str | None,
    as_json: bool,
    rows: bool,
) -> None:
    """Find what was written about QUESTION, by its words and by its meaning.

    Without QUESTION, a terminal gets the interactive search: results as you type, those that
    contain your words first and newest first, and Tab to filter them.

    Shows the best entry of each ticket, conversation, commit or file, with its date and
    who said it, best match first. There is always a match, even when nothing really fits:
    read the entry before relying on it.
    """
    from dotcli.core import ui
    from dotcli.recall import search as finder

    if not question and not ui.interactive():
        raise click.UsageError("Missing argument 'QUESTION...'.", ctx)
    source = _source(project)
    if not question:
        from dotcli.recall import picker

        options = ["-n", str(limit or _BROWSED)]
        options += [word for kind in kinds for word in ("-c", kind)]
        options += ["--open"] * only_open + ["--mine"] * mine
        options += ["--since", since] if since else []
        options += ["--before", before] if before else []
        _warn_if_stale(source)
        picker.browse(source, options)
        return
    if rows and not "".join(question).strip():
        return
    limit = limit or _SHOWN
    rules: list[dict[str, Any]] = []
    if only_open:
        rules.append(finder.rule("state", "eq", "open"))
    if mine:
        rules.append(finder.rule("by", "eq", "you"))
    if since:
        rules.append(finder.rule("date", "gte", since))
    if before:
        rules.append(finder.rule("date", "lte", before))
    implied = ("tickets",) if only_open else ("talks",) if mine else finder.HISTORY
    hits = finder.find(
        source,
        " ".join(question),
        kinds=kinds or implied,
        rules=rules,
        limit=limit,
        newest=rows,
    )
    if rows:
        for hit in hits:
            ui.out(_row(source, hit))
        return
    _warn_if_stale(source)
    if as_json:
        ui.print_json([dataclasses.asdict(hit) for hit in hits])
        return
    for hit in hits:
        _show(source, hit)
    if not hits:
        ui.info("nothing found")
    elif len(hits) == limit:
        ui.out(_style(f"The first {limit}; -n {limit * 5} shows more.", dim=True))


@group.command()
@click.argument("number")
@click.option("-n", "limit", default=8, show_default=True, help="How many of each.")
@_project
@_json
def issue(number: str, limit: int, project: str | None, as_json: bool) -> None:
    """Brief ticket NUMBER (12, or repo#12 for the project's other repositories).

    Shows what it waits on and holds up, who mentions it, what was filed after it and may
    change or replace it, what else is open in those tickets' milestones, and similar
    earlier work. Later and earlier work is found by likeness, so some will not matter.
    """
    from dotcli.core import ui
    from dotcli.recall import search as finder

    source = _source(project)
    found = finder.brief(source, number, limit=limit)
    _warn_if_stale(source)
    if as_json:
        shown = dataclasses.asdict(found)
        del shown["tickets"]
        ui.print_json(shown)
        return

    def line(key: str) -> str:
        ticket = found.tickets[key]
        facts = [ticket["state"], f"opened {ticket['date']}", ticket["milestone"]]
        return f"  {key} {ticket['title'][:85]}  ({', '.join(f for f in facts if f)})"

    ui.out(_style(f"{found.key} {found.ticket['title']}", bold=True))
    facts = [found.ticket["kind"], found.ticket["state"], f"opened {found.ticket['date']}"]
    ui.out(f"  {' · '.join(facts)} · milestone: {found.ticket['milestone'] or 'none'}\n")

    def listed(heading: str, keys: list[str]) -> None:
        ui.out(_style(heading, bold=True))
        for key in keys[:_LISTED]:
            ui.out(line(key))
        if len(keys) > _LISTED:
            ui.out(f"  and {len(keys) - _LISTED} more")
        ui.out()

    for heading, keys in found.links.items():
        listed(heading, keys)
    if found.mentions:
        ui.out(_style("Mentioned by, newest first", bold=True))
        for mention in found.mentions:
            kind = mention["path"].partition("/")[0].removesuffix("s")
            ui.out(f"  {mention['date'] or '          '} {kind}: {mention['title'][:95]}")
        ui.out()
    if found.later:
        # Agents dismissed open plans from the excerpt alone until told to read them.
        ui.out(_style("Filed after it, and may change or replace it", bold=True))
        ui.out("Read the open ones before ruling them out.\n")
        for hit in found.later:
            _show(source, hit)
    for plan, keys in found.plans.items():
        listed(f"Everything still open in the milestone: {plan}", keys)
    if found.earlier:
        ui.out(_style("Similar earlier work\n", bold=True))
        for hit in found.earlier:
            _show(source, hit)


@group.command()
@click.argument("base", required=False)
@_project
def similar(base: str | None, project: str | None) -> None:
    """Compare what this change adds with the code that is already there.

    Takes each function and type added since BASE (by default, where the branch left the
    default branch), committed or not, and lists the existing code closest to it in the
    same language. Read both before writing one off: the closest code is always listed,
    alike or not.

    Existing code is as of the last refresh, so two copies within one unmerged branch do
    not find each other.
    """
    from dotcli.core import git, ui
    from dotcli.recall import similar as finder

    root = git.toplevel()
    if root is None:
        raise DotError("not in a git checkout")
    source = _source(project)
    added = finder.new_definitions(root, base)
    _warn_if_stale(source)
    if not added:
        ui.out("No new definitions in this change.")
        return
    for definition in added[: finder.CHECKED]:
        ui.out(_style(f"{definition.path}:{definition.line}  {definition.name}", bold=True))
        for hit in finder.closest(source, definition):
            ui.out(f"  {_title(hit)}:{hit.line}  {_excerpt(hit.snippet)}".rstrip())
        ui.out()
    if len(added) > finder.CHECKED:
        rest = len(added) - finder.CHECKED
        ui.out(f"{rest} more new definitions not checked; give a later BASE to narrow it.")


def _refresh(source: Source) -> None:
    from dotcli.core import ui
    from dotcli.recall import export

    if export.refreshed(source) is None:
        ui.info(f"{source.name}: the first refresh embeds everything and can take a while")
    done = export.refresh(source)
    changes = f"{done.added} added, {done.changed} changed, {done.removed} removed"
    ui.info(f"{source.name}: {changes} in {done.seconds:.0f}s")


@group.command()
@click.option("--all", "everything", is_flag=True, help="Every project on this machine.")
@_project
def refresh(everything: bool, project: str | None) -> None:
    """Take in new tickets, conversations, commits and code, and embed what changed.

    Commits and code are read from the checkout's copy of origin's default branch, so they
    are as new as its last git fetch. A failed refresh changes nothing.
    """
    from dotcli.core import ui
    from dotcli.recall import config

    failed = False
    for source in config.every() if everything else [_source(project)]:
        try:
            _refresh(source)
        except (DotError, OSError, ValueError, subprocess.SubprocessError) as err:
            if not everything:
                raise
            ui.warn(f"{source.name}: {err.message if isinstance(err, DotError) else err}")
            failed = True
    if failed:
        raise Exit(FAILURE)


@group.command()
def status() -> None:
    """List the projects on this machine, what is indexed and when it was refreshed."""
    from dotcli.core import ui
    from dotcli.recall import config, export

    sources = config.every()
    if not sources:
        raise DotError("recall covers no project on this machine (dot recall init)")
    rows = [
        (
            source.name,
            f"refreshed {_age(source)}",
            ", ".join(f"{n} {kind}" for kind, n in export.counts(source).items()) or "empty",
        )
        for source in sources
    ]
    ui.out(ui.table(rows))


@group.command()
@click.option(
    "--folder",
    "folders",
    multiple=True,
    type=click.Path(path_type=Path),
    help="Another folder its conversations were held in; repeatable, and it may be gone.",
)
@click.option(
    "--repo",
    "repos",
    multiple=True,
    metavar="OWNER/REPO",
    help="Another repository that is part of the project; repeatable.",
)
def init(folders: tuple[Path, ...], repos: tuple[str, ...]) -> None:
    """Add the current project, or what is new about it, and index it.

    Finds the other folders the project was worked on from by itself: second clones, and
    folders it has since moved away from. Run it again after a move, or to add a folder or
    repository. The settings are committed and pushed in agent-files.
    """
    from dotcli.core import agentfiles, fs, ui
    from dotcli.projects.project import Project
    from dotcli.recall import config, places, qmd, tracker
    from dotcli.wt import forge

    def short(folder: Path) -> str:
        return fs.tilde(folder, Path.home())

    qmd.require()
    here = Project.detect()
    tracker.Forge.of(here.root)
    origin = forge.origin_host_repo(here.root)
    assert origin is not None  # Forge.of has checked it
    root = agentfiles.ensure()
    covered = config.of_repo(*origin)
    name = covered.name if covered else here.name
    file = config.file_of(name)
    folders = tuple(f.absolute() for f in folders)
    if covered:
        before = text = file.read_text()
        if not covered.checkout.is_dir():
            if origin[1] != covered.repos[0]:
                raise DotError(
                    f"{name} is no longer at {short(covered.checkout)};"
                    f" run this in its clone of {covered.repos[0]}"
                )
            ui.info(f"{name} has moved here from {short(covered.checkout)}")
            text = config.move(before, short(here.root))
            folders = (covered.checkout, *folders)
        elif not covered.covers(here.root):
            ui.info(f"{origin[1]} is part of {name}")
            folders = (here.root, *folders)
    elif file.exists():
        other = config.load(name)
        raise DotError(f"another project is already called {name}: {other.repos[0]}")
    else:
        before = ""
        text = f"checkout: {short(here.root)}\nrepos:\n  - {origin[1]}\n"

    known = config.parse(name, text)
    text = config.extend(text, "repos", [r for r in repos if r not in known.repos])
    found = places.look(known.checkout, config.parse(name, text).repos)
    taken = {f for other in config.every() if other.name != name for f in other.folders}
    sure = {f: n for f, n in found.sure.items() if f not in taken}
    added = [f for f in dict.fromkeys([*folders, *sure]) if not known.covers(f)]
    text = config.extend(text, "folders", [short(f) for f in added])
    source = config.parse(name, text)

    for folder in added:
        held = f" ({sure[folder]} conversations)" if folder in sure else ""
        ui.info(f"Also covers {short(folder)}{held}")
    for folder, number in found.unsure.items():
        if not source.covers(folder):
            ui.info(
                f"Not added, it is gone and only its name fits: {number} conversations in"
                f" {short(folder)} (add it with --folder)"
            )
    if text != before:
        file.parent.mkdir(parents=True, exist_ok=True)
        fs.atomic_write(file, text)
        agentfiles.commit(
            root,
            f"projects/{name}/{config.FILE}",
            f"feat({name}): {'extend' if covered else 'add'} recall config",
        )
    _refresh(source)
