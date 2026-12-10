---
name: agents-md
description: Create, structure, audit, or prune a project's `AGENTS.md` file — both layout and what content earns a spot. Use when asked to write an `AGENTS.md`, set up `AGENTS.md` for a new project, review or clean up an existing `AGENTS.md`, or decide what belongs in `AGENTS.md`. Not for `~/.dotfiles/ai/` global skills/rules (`agent-files`).
---

# Structuring and Auditing `AGENTS.md`

`AGENTS.md` is always-loaded context for coding agents working in one repository. Every line is paid on every prompt across every session, so it is a **constraint sheet**, not documentation. Its job is to prevent real mistakes an agent would otherwise make in this specific codebase.

The most common AI failure mode is generating a bloated `AGENTS.md` that duplicates `README.md`, dumps a directory tree that rots on the next refactor, restates generic language advice the model already knows, or invents conventions the repo does not actually follow. Bloated instruction files get skimmed and ignored.

## The inclusion test

Apply this to every section and bullet before writing or keeping it:

> Would a capable engineer new to this repo run the wrong command, break a hidden invariant, or violate a non-obvious local convention without this line?

If **no**, cut it. If a repo has no real constraints yet, **do not create `AGENTS.md` just to have one.**

## What belongs in `AGENTS.md`

Target **under 200 lines** — shorter is better, and skip the file altogether if there is nothing real to say. Include only what actually exists in the repo:

| Section | What to put in it |
|---|---|
| **One-line orientation** | What the repo is and any non-obvious runtime/version floor (e.g., "Bash 3.2 compatible", "Go 1.25", "single static binary"). One short paragraph max. |
| **Verify / build / test commands** | Exact commands an agent must run before claiming done (fast check vs. full suite, lint, typecheck, build), plus non-obvious flags or env requirements. |
| **Hard invariants & "do not" rules** | Things that look safe but break the system: generated files never to hand-edit, files owned by another tool, append-only data stores, backwards-compatibility promises, privacy/secret rules, explicit "no tests" overrides. |
| **Divergent local conventions** | Only where this repo *differs* from standard defaults (e.g., `tofu` not `terraform`, `uv` not `pip`, custom error wrapping, specific formatting/layout rules). |
| **Non-obvious gotchas & coupling** | Hidden cross-file dependencies ("changing schema X requires regenerating Y"), stateful/port-conflicting test traps, environment quirks. |
| **Docs index (progressive disclosure)** | A short table of deeper docs (`docs/*.md`, ADRs, runbooks) stating **when** to load each one — instead of inlining manuals into `AGENTS.md`. |

## What does NOT belong in `AGENTS.md`

| Do not put this in `AGENTS.md` | Where it goes instead |
|---|---|
| Product pitch, feature catalog, human onboarding, getting-started walkthrough | `README.md` (see `agents-vs-readme.md`) |
| Full directory tree or file-by-file tour | Nowhere — agents can inspect the tree, and static trees rot |
| Generic language/framework best practices ("write clean Go", "handle errors") | Already covered by skills and training |
| Personal or session workflow policy (branch naming, merge policy, issue drafts, shared resource claims) | `.agents/profile.md` (or overlay `profile.md`) via `/onboard` |
| Private or work-only notes in a repo that cannot commit `AGENTS.md` | `dot agent link` overlay (`~/.dotfiles/agent-files/projects/<name>/AGENTS.md`) |
| Secrets, tokens, account IDs, hardcoded personal paths | Never in tracked files |
| Migration history or changelogs ("formerly in X", "added in Phase 2") | Git history |

## Structure & placement rules

- **Progressive disclosure over monoliths.** When a topic needs more than ~10 lines (architecture deep dive, deployment mechanics, schema reference), put it in `docs/<topic>.md` and add one row to a **Docs index** table in `AGENTS.md` saying when to read it.
- **Use nested `AGENTS.md` carefully.** Nested files should only *add* rules for their directory and **never contradict the parent** (Claude Code, OpenCode, and Antigravity combine files cumulatively without conflict resolution; only Grok documents deeper-wins). Do not put anything essential *only* in a nested file: Claude Code and OpenCode load subfolders below the start folder when reading into them, whereas Antigravity and Grok do not.
- **Never add `CLAUDE.md` or `CLAUDE.local.md` next to `AGENTS.md`.** Claude Code reads `AGENTS.md` natively, and ignores it when a `CLAUDE.md` or `CLAUDE.local.md` sits in the same or a parent directory.
- **Direct, imperative voice.** Use concrete commands, paths, and "Do / Do not" rules — not essays or hedging prose.

## Minimal example

````markdown
# AGENTS.md — <project-name>

<One sentence: what this repo builds and any non-obvious runtime constraint.>

## Verify before claiming done

```bash
just check        # lint + typecheck + unit tests
```

## Non-obvious rules & invariants

- **Never hand-edit `gen/`** — generated from `schema/*.sql` via `just sqlc`.
- **Database migrations are forward-only** — never edit an already-merged file in `migrations/`.
- **No external network in unit tests** — use the fixtures in `testdata/`.

## Coupling / gotchas

- Adding a CLI flag in `cmd/root.go` requires updating `docs/cli.md` in the same commit.

## Deeper docs (load only when relevant)

| Doc | Load when… |
|---|---|
| `docs/architecture.md` | Changing request routing or storage layout |
| `docs/deploy.md` | Touching release pipelines or container builds |
````

## Workflow

### Creating an `AGENTS.md` for a repo

1. **Read the repo first** — inspect `README.md`, build/task files (`justfile`, `Makefile`, `package.json`, `Cargo.toml`, `pyproject.toml`, `go.mod`), CI workflows, and existing `docs/`.
2. **Check if it is even needed.** For a brand-new or trivial repo with standard tooling and no gotchas yet, tell the user and skip creating one unless they have specific constraints to capture.
3. **Extract only real facts** — exact verify commands, real invariants, real gotchas. Never invent policies, tools, or conventions the repo does not use.
4. **Keep workflow policy out** — if the user wants branch/merge/issue policy recorded, note that `/onboard` writes that to `.agents/profile.md`.
5. **Check placement** — tracked `AGENTS.md` for repos that commit agent files; `dot agent link` overlay for repos that keep agent files out of git.

### Auditing or pruning an existing `AGENTS.md`

1. Read `AGENTS.md` (and `README.md` if present, to spot duplication).
2. Run every section through the **inclusion test** and the **does-not-belong** table.
3. Flag and propose cuts for:
   - README overlap (replace with a pointer if needed)
   - Directory trees or stale file lists
   - Generic advice that does not change behavior
   - Stale rules that no longer match the repo (verify against actual files/commands)
   - Long reference blocks that should move to `docs/` with an index row
   - Legacy `## Project profile` sections that should move to `.agents/profile.md` via `/onboard`
4. Keep the diff tight and verify any commands named in `AGENTS.md` actually exist in the repo.
