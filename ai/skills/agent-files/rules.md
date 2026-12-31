# Rules & Instructions

A **rule** is always-loaded context: text the agent reads in every session on every harness. Which guidance belongs in a rule and which in a skill is decided by the table in the repo's `AGENTS.md` ("Agent context: what goes where"); read it first. In short: boundaries and the defaults that apply to nearly every task are rules, written as actions the agent visibly takes, within the word budget; anything tied to a technology, tool or formal act is a skill.

The two common failure modes are opposite: a technology procedure pasted into a rule, and a default the user keeps repeating left in a skill that agents never load.

## How the harnesses load instructions

| Source path | Grok | OpenCode | Claude Code | Antigravity | Topsoil |
|---|---|---|---|---|---|
| `~/.grok/AGENTS.md` | yes (`dot ai env`) | no | no | no | no |
| `~/.grok/rules/*.md` | yes (flattened from `ai/rules/**`) | no | no | no | no |
| `~/.config/opencode/AGENTS.md` | no | yes (`dot ai env`) | no | no | no |
| `opencode.json` `instructions: [...]` | no | yes (installer writes `ai/rules/**/*.md` paths) | no | no | no |
| `~/.claude/CLAUDE.md` | no | no | yes (`dot ai env`) | no | no |
| `~/.claude/rules/*.md` | no (compat off) | no | yes (flattened from `ai/rules/**`) | no | no |
| `~/.gemini/config/AGENTS.md` | no | no | no | yes (`dot ai env`) | no |
| `~/.gemini/config/rules/*.md` | no | no | no | yes (`always_on` `@`-include stubs) | no |
| `~/.topsoil/TOPSOIL.md` | no | no | no | no | yes (`@~/…` includes of `ai/rules/**` and `~/.topsoil/AGENTS.md`) |
| `~/.topsoil/AGENTS.md` | no | no | no | no | yes (`dot ai env`, included from `TOPSOIL.md`) |
| Project `AGENTS.md` | yes (documents root → start dir) | yes (start dir upward + nested on read/list) | yes (start dir upward + nested on read) | yes (workspace root upward; no subfolders below) | yes |

Claude loads `~/.claude/rules/` files with no `paths:` frontmatter in every session. **Don't author a project `CLAUDE.md`.** If one sits beside `AGENTS.md`, Claude Code reads only the `CLAUDE.md`. Foreign repos may still have them — migrate to `AGENTS.md` (`dot project` already does this).

## What this repo does

`install_ai_grok` and `install_ai_claude` flatten `ai/rules/**/*.md` into `~/.grok/rules/<basename>.md` and `~/.claude/rules/<basename>.md` (Grok scans one level, not `rules/common/`). When `~/.cursor` exists, `install_ai_grok` also renders `alwaysApply: true` `.mdc` files into `~/.cursor/rules/<stem>.mdc` for the Grok Build desktop app (whose Cursor agent host walks ancestor `.cursor/rules/` folders up to `$HOME/.cursor/rules/`). Basenames must be unique. `install_ai_opencode` lists the same files in `opencode.json` `instructions: [...]`. `install_ai_antigravity` writes `trigger: always_on` stubs in `~/.gemini/config/rules/<basename>.md` that `@[label](path)`-include the canonical files in `ai/rules/` (Antigravity skips a rule without a trigger). `install_ai_topsoil` writes `~/.topsoil/TOPSOIL.md` as `@~/…` includes of the same files plus `@~/.topsoil/AGENTS.md`. The marker comment has no `@`, because Topsoil treats `@path` in ordinary text as an include.

```
ai/rules/
├── common/
│   ├── tools.md
│   └── git-flow.md
└── …
```

Categories are conventional, not enforced. Subdirectories nest freely in the source tree; only the basename is live for Grok and Claude.

## Portability

Write rules for "the agent" — not for a specific runtime. They load on every session in every harness.

A good rule is short, declarative, and brand-free:

```
Always prefer `tofu` over `terraform` in command examples.
Never commit `.env`, `credentials.json`, or `secrets.yaml`.
```

A bad rule pins to a runtime:

```
In Grok, when using the Read tool, always check file size first.
```

## Authoring a rule

```markdown
# (no frontmatter required)

Always prefer `tofu` over `terraform` in command examples.

Never commit files named `.env`, `credentials.json`, `secrets.yaml`.

When unsure about a command's destructiveness, ask before running.
```

Plain markdown. No `name:` field, no trigger string.

### When to write a rule vs a skill

The full table and the rules for changing the set are in the repo's `AGENTS.md`. Before adding a rule line, search `ai/rules/` for one that already says it, and put the new line in the file for its moment in a task. A new technology skill also gets its name added to the "load the skill" line of the `tools` rule, because a description alone rarely gets a skill loaded outside Grok.

## Project-level rules

For one repo (not in dotfiles), write **`AGENTS.md`** at the project root. Every harness auto-loads it. Nested `AGENTS.md` files should only add rules for their directory and never contradict the parent (only Grok documents deeper-wins; Claude Code, OpenCode, Antigravity, and Topsoil combine files cumulatively without conflict resolution), and nothing essential should live only in a nested file (Antigravity does not load subfolders below the workspace folder, and Grok documents only root → start folder).

Don't add a `CLAUDE.md` that `@AGENTS.md`. If a foreign project already has `CLAUDE.md` and no `AGENTS.md`, leave it — Grok still recognizes the filename even with Claude *compat dirs* off (generic top-level `CLAUDE.md` stays recognized). Prefer `AGENTS.md` for anything new.

OpenCode can also list extra files in `opencode.json` `instructions`:

```json
{
  "instructions": [
    "CONTRIBUTING.md",
    "docs/*.md"
  ]
}
```

Globs and remote URLs (5s timeout) work. The installer already injects `ai/rules/**/*.md`; don't duplicate those by hand.

## Per-tool gotchas

### Grok
- Home rules: `~/.grok/rules/*.md` then `~/.grok/AGENTS.md`.
- Project: documents loading `AGENTS.md` from the repo root down to the start folder.
- Flattened install — two source files named `conventions.md` in different categories collide.

### OpenCode
- Rules arrive via `instructions: [...]`, not a rules dir.
- Project `AGENTS.md` walks upward from the start folder to home (or project root outside home), and loads nested files when reading or listing in their folder.

### Claude Code
- Home rules: `~/.claude/rules/*.md` then `~/.claude/CLAUDE.md`. Same flattening collision as Grok.
- Project `AGENTS.md` walks upward from the start folder (past repo root) and loads nested files when reading into their folder; ignored if `CLAUDE.md` or `CLAUDE.local.md` exists in the same or a parent folder.

### Antigravity
- Home rules: `~/.gemini/config/rules/*.md` (`always_on` `@`-include stubs) and `~/.gemini/config/AGENTS.md`.
- Project `AGENTS.md` loads from the workspace folder upward; does not load subfolders below the workspace folder.

### Topsoil
- Home rules: `~/.topsoil/TOPSOIL.md` includes `ai/rules/**/*.md` and `~/.topsoil/AGENTS.md`. There is no user rules folder.
- Project `AGENTS.md`, `CLAUDE.md`, and `TOPSOIL.md` load from the repo root.

## Editing rules

Edit `ai/rules/<category>/<name>.md` in a dotfiles worktree. Once it lands, `dot self update` makes it live (re-flatten + regenerate OpenCode `instructions` for new files).

## Minimal example

```markdown
# ai/rules/common/conventions.md

Always use `rg` instead of `grep` for code search.
Prefer `fd` over `find`.
Default to `tofu` (not `terraform`) in command examples.
When suggesting Kubernetes manifests, target API versions current as of 1.30+.
```
