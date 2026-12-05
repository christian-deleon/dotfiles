---
name: commit
description: Create git commits following the Conventional Commits specification. Use when the user asks to commit, write a commit message, 'wrap this up', 'finalize this', 'check this in', 'stage and commit'. Analyzes changes and drafts atomic commits with conventional types, scopes, and descriptions. Supports --no-verify to skip format/lint/test gates when the user is in a hurry.
argument-hint: "[--no-verify]"
---

# Conventional Commits

Create well-structured git commits following the [Conventional Commits](https://www.conventionalcommits.org/en/v1.0.0/) specification.

> **CRITICAL: Always split unrelated changes into separate commits.**
> The default assumption is that a working tree with multiple changed files contains multiple logical changes.
> You must actively justify bundling files together, not the other way around.
> A single commit is only appropriate when **every** changed file contributes to **one** purpose.
> When in doubt, split.

## Arguments

| Argument | Effect |
|----------|--------|
| `--no-verify` | Skip step 3 (format / lint / typecheck / test). Still create the commits. |

Also treat these as the same opt-out when the user says them in natural language: `no-verify`, `skip verify`, `skip verification`, `without verifying`, `don't verify`, `in a hurry`.

**Default is verify.** Only skip the gates entirely when the user explicitly opts out. Reusing a passing run from this conversation is still verifying — do not treat it as `--no-verify`. When skipping or reusing, say so once in the final summary — do not re-prompt or second-guess.

## Commit Message Format

```
<type>[optional scope]: <description>

[optional body]

[optional footer(s)]
```

The prefix is `type`, optional `(scope)`, optional `!`, then a colon and one space. The description follows the space directly. The body starts one blank line after the description. Footers start one blank line after the body (or after the description when there is no body).

### Types

Use `feat` for any commit that adds a feature and `fix` for any commit that fixes a bug. Do not file those under `chore`, `refactor` or another type. The other types are Angular-convention extras the spec allows but does not require.

| Type | Purpose | SemVer |
|------|---------|--------|
| `feat` | A new feature or capability | MINOR |
| `fix` | A bug fix | PATCH |
| `docs` | Documentation only (.md, .rst, docstrings, comments) — use ONLY if **no** source files with logic changed | - |
| `style` | Formatting, whitespace, semicolons — no logic change | - |
| `refactor` | Code restructuring — no new feature, no bug fix | - |
| `perf` | Performance improvement | - |
| `test` | Adding or correcting tests | - |
| `build` | Build system or external dependencies (npm, pip, cargo) | - |
| `ci` | CI/CD configuration (GitHub Actions, Jenkins, etc.) | - |
| `chore` | Maintenance tasks (deps, tooling, configs) | - |
| `revert` | Reverts a previous commit; add a `Refs:` footer with the reverted SHAs | - |

Any type can carry a breaking change (`!` or a `BREAKING CHANGE` footer), which maps to MAJOR regardless of type.

### Scope

Optional noun in parentheses describing the section of the codebase:

- `feat(auth):` `fix(api):` `docs(readme):` `refactor(parser):`
- Derive scope from the module, component, or area being changed
- Keep scopes consistent within a repository — check `git log --oneline` for existing conventions

### Description

Required by the spec: a short summary of the change, immediately after `: `.

House style (not required by the spec):

- Imperative mood: "add feature" not "added feature" or "adds feature"
- Lowercase first letter, no period at the end
- Under 72 characters total (type + scope + description)
- Focus on **why** or **what changed**, not implementation details

### Body

- Optional; starts one blank line after the description
- Free-form: any number of paragraphs
- House style: wrap at 72 characters; explain **what** and **why**, not **how**
- Use when the description alone is insufficient

### Footers

Each footer is `Token: value` or `Token #value`. The token uses `-` instead of spaces (`Reviewed-by`, `Refs`), except `BREAKING CHANGE`. A value may span lines. Pass the body and the footers as separate `-m` paragraphs so a blank line separates them.

- `BREAKING CHANGE: <explanation>` — breaking API change (MAJOR in SemVer). Must be uppercase and followed by a colon and space. `BREAKING-CHANGE` is equivalent.
- `Refs: #123` or `Closes #456` — link to issues/tickets
- Alternatively put `!` immediately before the colon: `feat(api)!: remove legacy endpoint`. With `!`, the footer may be omitted and the description must say what broke.

## Workflow

When asked to commit changes, follow these steps **in order**:

### 1. Assess the Current State

On a detached HEAD in a linked worktree with no rebase or bisect running, name
the branch before anything else, following the `detached-session-folders` rule:
read `New work:` and `Branch naming` from `wto profile`, and file the issue
first when that line says `issue and branch`. When the user asked to commit,
push, or open a merge request, that ask is the agreement — create the branch
now and do not stop to confirm the name, even with no profile. If the session
referenced a Jira key, put it in the branch name after the type. Do not invent
a key. If the profile's `Branch naming` already gives the pattern, follow it.
Do not skip the issue when `New work:` says `issue and branch`.

Run these commands in parallel to understand what needs to be committed:

```bash
git status
git diff              # unstaged changes
git diff --cached     # staged changes
git log --oneline -10 # recent commits for style/scope reference
```

### 2. Check for Sensitive Files

**NEVER commit files that likely contain secrets:**

- `.env`, `.env.*` (except `.env.example`)
- `credentials.json`, `secrets.yaml`, `*token*`, `*secret*`
- Private keys (`*.pem`, `*.key`, `id_rsa*`)
- `opencode.json` (may contain resolved secrets — use `.tpl` instead)

If the user explicitly asks to commit these, **warn them** and ask for confirmation.

### 3. Verify Before Commit — MANDATORY (unless `--no-verify` or already verified)

> **CRITICAL: Never create a git commit until the pending changes are verified — unless the user explicitly passed `--no-verify` (or an equivalent phrase above).**
> A passing run from **this conversation** that covers the current tree counts — do not re-run it. A clean `git status` is not enough.

**If `--no-verify` (or equivalent) was given:** skip this entire step and continue to step 4. Do not run formatters, linters, typechecks, or tests as part of this skill. Proceed immediately.

**If this conversation already ran a gate on the pending tree:** do not run that gate again. Reuse it when all of these are true:

- Tool output in this conversation shows that command passed (exit 0 or the project's success signal) — not a memory of an earlier session.
- The pending paths are in scope for that run (same or broader than this step would run).
- No edits to those files since that run.

Reuse per gate. If tests already passed on this tree, do not test again; if format or lint never ran, still run those. This is not `--no-verify`. Say so once in the final summary (e.g. "reused this session's `cargo test`; ran `cargo fmt --check`").

If any condition fails, or you cannot point at the passing output, run that gate now.

**Otherwise, before drafting or creating any commits**, format and verify the changes. Scope verification to what actually changed when the project supports that; otherwise run the full project check.

#### Discover the project's gates

Prefer the repo's own documented commands over inventing a pipeline. Look, in order:

1. **Agent/project docs** — `AGENTS.md`, `CLAUDE.md`, `CONTRIBUTING.md`, README sections on verify/check/test
2. **Task runners** — `justfile`, `Makefile`, `package.json` scripts, `Taskfile`, etc. for recipes named like `verify`, `check`, `test`, `lint`, `fmt`, `format`
3. **Language defaults** when no project recipe exists — e.g. formatter + linter + typecheck + tests for the stack in use (`cargo fmt`/`clippy`/`test`, `ruff`/`pyright`/`pytest`, `prettier`/`eslint`/`tsc`, etc.)

#### What "verified" means

For the paths touched by the pending changes, ensure all of the following that apply:

- **Formatted** — project formatter applied or check-mode clean
- **Lint/static analysis clean** — no clippy/eslint/ruff (etc.) errors the project treats as blocking
- **Compiles / typechecks** — no syntax or type errors
- **Tests** — run the relevant suite when the project expects tests before commit (or when logic changed and a fast targeted test exists)

Use the **narrowest sufficient gate**: if the project has path-scoped recipes (e.g. only verify the crate or package you touched), use those. Do not skip gates the project marks as required for commit, except to reuse a passing run from this conversation on the unchanged tree.

#### On failure

1. **Stop.** Do not stage or commit.
2. Fix format, lint, type, and test failures.
3. Re-run the same verification until it passes.
4. If a tool auto-fixed files, include those fixes in the appropriate logical commit group(s) later — never leave auto-fixes unstaged.

Run verification **once** against the full pending tree — once this session, not once per split commit, and not again at `/commit` if this conversation already produced a passing run that covers the current tree.

If the repo truly has no verify/format/test tooling and the change is docs-only or similarly inert, note that in the final summary and proceed. When in doubt whether prior coverage matches the current tree, run the missing gates — do not re-run a passing coverage you can point to.

### 4. Identify Logical Groups — ALWAYS DO THIS

**Default assumption: changes need multiple commits.** Start by treating every changed file as its own potential commit, then merge files together ONLY when they clearly serve the same purpose. Never start from the assumption that everything is one commit.

Follow this process:

1. **List every changed file** and write a one-line summary of what changed in each
2. **Group files by purpose** — ask: "does this file change for the same reason as that one?"
3. **Assign a conventional commit type to each group** — if a group needs two types, split it further
4. **Verify each group** — every file in a group must belong; remove files that don't fit

**Grouping strategy (merge files only when):**

- **Same feature/purpose** — all files contributing to a single feature = one commit
- **Tightly coupled** — a code change and its directly corresponding test = one commit
- **Same type AND scope** — e.g., two related doc updates = one commit

**You MUST split into multiple commits when ANY of these are true:**

- Changes touch unrelated features, bug fixes, or modules
- There are new features mixed with unrelated refactors or cleanups
- Test additions cover different functionality than other code changes
- Documentation updates are not about the code changes present
- Dependency/config updates are mixed with feature or fix work
- Different conventional commit types apply (`feat` + `fix`, `refactor` + `docs`, etc.)

**A single commit is ONLY appropriate when ALL of these are true:**

- Every changed file contributes to exactly one purpose
- A single conventional commit type covers all changes
- You can write one commit message that accurately describes everything without using "and" to join unrelated clauses

### 5. Draft Commit Messages

For each logical group, draft a commit message.

**When a group mixes concerns that cannot be split** (e.g. a bug fix that required adding a new helper, or a refactor that also fixed a latent bug), pick the type that reflects the **primary intent** of the change. Mention secondary concerns in the body, not the subject line. Never use `docs` if any file with real logic changed — use `feat`, `fix`, `refactor`, or `chore` instead and note the doc updates in the body.

```
<type>[(<scope>)][!]: <imperative description under 72 chars>
```

Add a body if the change is non-trivial — explain the reasoning, not the diff.

**Good examples:**

```
feat(auth): add OAuth2 login flow with Google provider
fix(api): prevent null pointer when user profile is incomplete
refactor(db): extract connection pooling into dedicated module
docs(readme): add setup instructions for local development
test(auth): add integration tests for token refresh logic
chore(deps): bump express from 4.18.2 to 4.19.0
build(docker): add multi-stage build for smaller production image
ci(actions): add caching for node_modules in CI pipeline
perf(query): add index on users.email for faster lookups
style(lint): apply prettier formatting to src/
feat(api)!: change response envelope from {data} to {result}

BREAKING CHANGE: API consumers must update response parsing
to use `response.result` instead of `response.data`.
```

**Bad examples (avoid these):**

```
update files                     # vague, no type
feat: Changes                    # not imperative, capitalized
Fixed the bug in the thing       # no type, past tense, vague
feat(auth): added new feature.   # past tense, period, redundant
WIP                              # not a meaningful commit
```

### 6. Execute the Plan

**Do not ask for confirmation — just create the commits.** The user trusts you to make good grouping decisions. Proceed directly to creating commits based on your analysis from step 4 — but only after step 3 verification passed, was reused from this session, or was explicitly skipped via `--no-verify`.

- If you identified multiple logical groups, commit them in dependency order
- If you identified only one logical group, commit it
- Never stall asking "does this grouping look right?" — act on your analysis

### 7. Create the Commits

For each logical group, in dependency order (foundational changes first):

```bash
git add <files>
git commit -m "<type>[(<scope>)][!]: <description>" -m "<body if needed>" -m "<footers if needed>"
```

After all commits, run `git status` to verify everything is clean.

### 8. Handle Pre-commit Hook Failures

If a commit fails due to a git pre-commit hook (linting, formatting, etc.):

1. Review the hook output to understand what changed
2. If the hook auto-fixed files, stage the fixes and create a **new** commit — do NOT amend
3. If the hook rejected the commit, fix the issue and create a **new** commit
4. Never use `--no-verify` to skip hooks unless the user explicitly asks

## Rules

- **Verify before commit** — the pending tree must have passed the project's gates in this session. Reuse a passing run if nothing changed since; do not re-run it because this skill asked. Only skip entirely when the user passed `--no-verify`
- **Never commit broken work** — unformatted code, lint failures, type errors, or failing tests must be fixed first (does not apply when `--no-verify` was requested)
- **Honor `--no-verify`** — when the user opts out, skip verification without arguing; note the skip once in the summary
- **Split by default** — multiple logical changes = multiple commits. Always. No exceptions.
- **Never bundle unrelated changes** — a commit touching auth AND docs AND deps is a red flag; split it
- **Never push** unless the user explicitly asks or the project profile says `Publish work: auto`
- **Never amend** commits you did not create in the current session
- **Never force push** — warn the user if they request it
- **Never create empty commits** — if there are no changes, say so
- **Respect existing conventions** — check `git log` for the repo's existing scope and type patterns
- **Atomic commits** — each commit should be independently meaningful and not break the build
- **Logical order** — when creating multiple commits, order them so each is independently valid (e.g., add dependency before the code that uses it)

### Anti-patterns — DO NOT do these

- Committing without formatting or running the project's verify/check/test gates (unless the user explicitly passed `--no-verify`, or this session already produced a passing run that covers the current tree)
- Re-running a passing format/lint/test gate on an unchanged tree because this skill's verify step asked again
- Treating a failed, partial, or pre-edit run as "already verified"
- Skipping verification on your own initiative, or because "CI will catch it" / "we're in a hurry" when the user did not ask to skip
- Committing known-broken code "to fix later" without an explicit `--no-verify` from the user
- Committing all changes as `chore: update files` or `feat: implement changes` — this is always wrong
- Using a single commit with "and" joining unrelated work (e.g., "add auth **and** fix typos **and** update deps")
- Staging everything with `git add .` or `git add -A` without first grouping by purpose
- Treating the entire working tree as one logical unit without analyzing individual file changes
