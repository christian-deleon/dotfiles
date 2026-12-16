---
name: agents-md
description: Create, structure, audit, or prune a project's `AGENTS.md` file — both layout and what content earns a spot. Always use `AGENTS.md` only (never create `CLAUDE.md`, even if asked — Claude Code reads `AGENTS.md` natively). Use when asked to write, set up, review, or clean up `AGENTS.md` or `CLAUDE.md`. Not for `~/.dotfiles/ai/` (`agent-files`).
---

# Structuring and Auditing `AGENTS.md`

`AGENTS.md` is always-loaded context for coding agents working in one repository. Every line is paid on every prompt across every session, so it is a **constraint sheet**, not documentation. Its job is to prevent real mistakes an agent would otherwise make in this specific codebase.

The most common AI failure mode is generating a bloated `AGENTS.md` that duplicates `README.md`, dumps a directory tree that rots on the next refactor, restates generic language advice, or invents conventions the repo does not actually follow. Unnecessary lines hurt in two ways: agents follow them (adding exploration, test runs, and cost without improving outcomes), and longer files reduce adherence to the rules that actually matter.

## The inclusion test

Apply these three questions to every section and bullet before writing or keeping it:

1. Would a capable engineer new to this repo run the wrong command, break a hidden invariant, or violate a non-obvious local convention without this line?
2. Is this already written in `README.md`, existing docs, or config files the agent will read anyway?
3. Does this line make the agent do extra work that doesn't change the outcome?

Keep a line only if #1 is **yes** and #2 and #3 are **no**. If a repo has no real constraints yet, **do not create `AGENTS.md` just to have one.**

## What belongs in `AGENTS.md`

Target **under 200 lines** — shorter is better, and skip the file altogether if there is nothing real to say. Include only what actually exists in the repo:

| Section | What to put in it |
|---|---|
| **One-line orientation** | What the repo is and any non-obvious runtime/version floor (e.g., "Bash 3.2 compatible", "Go 1.25", "single static binary"). One short paragraph max. |
| **Verify / build / test commands** | Exact command(s) to run before claiming done (fast check vs. full suite, lint, typecheck, build), plus non-obvious flags or env requirements. Avoid broad rules like "run the full suite after every edit." |
| **Hard invariants & "do not" rules** | Things that look safe but break the system: generated files never to hand-edit, files owned by another tool, append-only data stores, backwards-compatibility promises, privacy/secret rules, explicit "no tests" overrides. |
| **Divergent local conventions** | Only where this repo *differs* from standard defaults (e.g., `tofu` not `terraform`, `uv` not `pip`, custom error wrapping, specific formatting/layout rules). |
| **Non-obvious gotchas & coupling** | Hidden cross-file dependencies ("changing schema X requires regenerating Y"), stateful/port-conflicting test traps, environment quirks. |
| **Docs index (progressive disclosure)** | A short table of deeper docs (`docs/*.md`, ADRs, runbooks) using **plain paths** (never `@` imports) and stating **when** to load each one. |

## What does NOT belong in `AGENTS.md`

| Do not put this in `AGENTS.md` | Where it goes instead |
|---|---|
| Product pitch, feature catalog, human onboarding, getting-started walkthrough | `README.md` (see the `code-and-docs` rule) |
| Full directory tree or file-by-file tour | Nowhere — agents can inspect the tree, and static trees rot |
| Generic language/framework best practices ("write clean Go", "handle errors") | Already covered by skills and training |
| Personal or session workflow policy (branch naming, merge policy, issue drafts, shared resource claims) | `.agents/profile.md` (or overlay `profile.md`) via `/onboard` — unless the project enforces it for every contributor (e.g., in CI) |
| Private or work-only notes in a repo that cannot commit `AGENTS.md` | `dot project link` overlay (`~/.dotfiles/agent-files/projects/<name>/AGENTS.md`) |
| Secrets, tokens, account IDs, hardcoded personal paths | Never in tracked files |
| Migration history or changelogs ("formerly in X", "added in Phase 2") | Git history |

## Structure & placement rules

- **Progressive disclosure with plain paths.** When a topic needs more than ~10 lines (architecture deep dive, deployment mechanics, schema reference), put it in `docs/<topic>.md` and add one row to a **Docs index** table in `AGENTS.md` saying when to read it. Use plain file paths, **never `@path` or `@[label](path)` imports** — Claude Code and Antigravity inline imports unconditionally, defeating progressive disclosure and counting toward Antigravity's 24 KB rule-file limit.
- **Use nested `AGENTS.md` carefully.** Nested files should only *add* rules for their directory and **never contradict the parent** (Claude Code, OpenCode, and Antigravity combine files cumulatively without conflict resolution; only Grok documents deeper-wins). Do not put anything essential *only* in a nested file: Antigravity does not load subfolders below the workspace folder, and Grok documents only root → start folder.
- **Use `AGENTS.md` only — never create `CLAUDE.md`, `.claude/CLAUDE.md`, or `CLAUDE.local.md`.** Claude Code reads `AGENTS.md` natively when those files are absent, and silently ignores `AGENTS.md` if any of them sits in the same or a parent directory. If asked to write a `CLAUDE.md`, write `AGENTS.md` instead.
- **Enforce exception-free rules with tools, not shouting.** Use direct, imperative prose ("Run X", "Never edit Y"). Stacking `CRITICAL` or `IMPORTANT` does not fix a rule that keeps getting ignored — rules that cannot have exceptions belong in a linter, CI check, or hook, with `AGENTS.md` pointing to the check.

## Minimal example

````markdown
# AGENTS.md — <project-name>

<One sentence: what this repo builds and any non-obvious runtime constraint.>

## Verify before claiming done

```bash
just check        # lint + typecheck + unit tests
```

## Non-obvious rules & invariants

- **Never hand-edit `gen/`** — generated from `schema/*.sql` via `just sqlc` (enforced by CI).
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
2. **Ask the user for observed friction** — the highest-signal lines come from real mistakes (things agents got wrong twice, code-review catches, corrections the user keeps repeating), not from summarizing the repo.
3. **Check if it is even needed.** For a brand-new or trivial repo with standard tooling and no real constraints yet, tell the user and skip creating one unless they have specific rules to capture.
4. **Extract only non-redundant facts** — exact verify commands, real invariants, divergent tools, and real gotchas. Exclude anything already covered in `README.md`, existing docs, or config files, and never invent policies the repo does not use.
5. **Show the draft and keep only user-confirmed lines.**
6. **Check placement** — tracked `AGENTS.md` for repos that commit agent files; `dot project link` overlay for repos that keep agent files out of git. Personal workflow policy belongs in `.agents/profile.md` via `/onboard`.

### Auditing or pruning an existing `AGENTS.md`

1. Read `AGENTS.md` (and `README.md` if present, to spot duplication).
2. Run every section through the **inclusion test** and the **does-not-belong** table.
3. Check for:
   - **README/doc overlap** (cut or replace with a plain-path docs index row)
   - **Directory trees, stale file lists, or generic advice**
   - **Expensive broad rules** (e.g., "run the full test suite after every change")
   - **Contradictions** across root `AGENTS.md`, nested `AGENTS.md` files, and global rules
   - **Shadowing** — any `CLAUDE.md`, `.claude/CLAUDE.md`, or `CLAUDE.local.md` on the path that silently disables `AGENTS.md` in Claude Code
   - **`@` imports** in a docs index that silently inline whole files
   - **Long reference blocks** that should move to `docs/` with an index row, and legacy `## Project profile` sections that should move to `.agents/profile.md` via `/onboard`
4. **Verify it actually works** — confirm the file loads (`/memory` in Claude Code, `grok inspect`) and run cheap verify commands named in `AGENTS.md` (confirm with the user before running slow or stateful suites).
