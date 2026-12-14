---
name: changelog
description: Show the last few releases of this project as a Keep a Changelog 2.0.0 changelog, from its CHANGELOG.md or, when there is none, written from git history and tags. Use for /changelog, optionally with a count.
argument-hint: "[number of releases, default 3]"
disable-model-invocation: true
user-invocable: true
---

# Changelog

This prints a short, readable changelog for the user in the format of [Keep a Changelog 2.0.0](https://keepachangelog.com/en/2.0.0/). It never writes or edits a file. If the project has a changelog, show its newest entries. If not, build the same output from the project's history.

The most common failure is dumping a git log. The spec says a commit is not a changelog entry: many commits do not matter to readers, and one change often spans several commits. Curate and rewrite, do not reword each commit.

`$ARGUMENTS` is how many releases to show; default 3. Never show the whole history.

## Format to output

- `## [version] - YYYY-MM-DD`, newest first, with `## [Unreleased]` on top only when it has content.
- Under each version, only the types that have entries, in this order: `Added`, `Changed`, `Deprecated`, `Removed`, `Fixed`, `Security`. No other headings.
- `Fixed`: the behavior was wrong. `Changed`: it worked as intended and now differs. `Security` entries lead with the CVE id when there is one.
- Mark breaking changes with `**Breaking:**` inside their type, and say which interface breaks. Keep an upgrade note to one line.
- Mark a pulled release `## [x.y.z] - YYYY-MM-DD [YANKED]`.
- A release may open with a one or two sentence summary, only when it is worth introducing.
- Plain, short wording, from the reader's side. Leave out refactors, CI, dependency bumps and other internals unless users feel them.
- Finish with the reference links for the versions shown (`[1.1.0]: <host>/compare/v1.0.0...v1.1.0`, `[Unreleased]: <host>/compare/<latest tag>...HEAD`) when a remote URL is known. Build them from the git remote and the repo's tag style.

## Source 1: the project has a changelog

Look for `CHANGELOG.md` in the repo root, then `HISTORY`, `NEWS`, `RELEASES` (any extension). Take `## [Unreleased]` if it has entries, then the newest N version sections as written. Show them as they are. Do not rewrite wording, and do not pad it from git. Use the version headings to find sections, since the file may be in either order.

If the file departs from the format (no brackets, other headings, no dates), show the entries anyway and add one line saying how it differs. Do not silently reformat someone else's file. If the file is empty or clearly stale next to newer tags, say so in one line and offer the history-built version.

## Source 2: no changelog

1. Run `git tag --sort=-creatordate` (or `-v:refname` for SemVer tags) and take the newest N tags. Date each with `git log -1 --format=%cs <tag>`.
2. For each, read the changes between it and the tag before it: `git log --no-merges --format='%h %s%n%b' <prev>..<tag>`. Look at the diff or changed files when a message is unclear. Group commits into the user-facing changes they make up, then sort each into one of the six types.
3. Anything after the newest tag goes under `Unreleased`.
4. With no tags at all, show only `Unreleased` from the last 20 or so non-merge commits, and say there are no tagged releases.
5. Conventional Commit types are a hint, not the answer: `feat` usually means Added, `fix` Fixed, a `!` or `BREAKING CHANGE` means a breaking entry. `chore`, `ci`, `test`, `docs` and `refactor` are usually left out.

Start the output with the standard preamble only for the history-built case, and say once that it was built from git, not read from a file:

```
# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/2.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).
```

State the real versioning scheme if the tags are not SemVer (CalVer, plain numbers).

## Done

Print only the changelog and, when needed, the one-line note about its source or differences. No recap of what you ran.
