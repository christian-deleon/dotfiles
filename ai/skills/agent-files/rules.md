# Rules & Instructions

A **rule** is always-loaded context — text the agent reads on every session, regardless of whether it's relevant. Think coding-style guides, project conventions, "never commit .env files". Rules are blunt instruments — every byte costs context for every prompt, so use them sparingly.

The most common AI failure mode is putting skill-shaped content into rules. A rule that says "when editing Terraform files, use the modern HCL syntax" should be a **skill** — that way it only loads when relevant. Rules are for stuff that genuinely applies to every interaction.

## How the harnesses load instructions

| Source path | Grok | OpenCode | Claude Code | Antigravity |
|---|---|---|---|---|
| `~/.grok/AGENTS.md` | yes (`dot agent env`) | no | no | no |
| `~/.grok/rules/*.md` | yes (flattened from `ai/rules/**`) | no | no | no |
| `~/.config/opencode/AGENTS.md` | no | yes (`dot agent env`) | no | no |
| `opencode.json` `instructions: [...]` | no | yes (installer writes `ai/rules/**/*.md` paths) | no | no |
| `~/.claude/CLAUDE.md` | no | no | yes (`dot agent env`) | no |
| `~/.claude/rules/*.md` | no (compat off) | no | yes (flattened from `ai/rules/**`) | no |
| `~/.gemini/config/AGENTS.md` | no | no | no | yes (`dot agent env`) |
| `~/.gemini/config/rules/*.md` | no | no | no | yes (`always_on` `@`-include stubs) |
| Project `AGENTS.md` | yes (documents root → start dir) | yes (start dir upward + nested on read/list) | yes (start dir upward + nested on read) | yes (workspace root upward; no subfolders below) |

Claude loads `~/.claude/rules/` files with no `paths:` frontmatter in every session. **Don't author a project `CLAUDE.md`.** If one sits beside `AGENTS.md`, Claude Code reads only the `CLAUDE.md`. Foreign repos may still have them — migrate to `AGENTS.md` (`dot agent` already does this).

## What this repo does

`install_ai_grok` and `install_ai_claude` flatten `ai/rules/**/*.md` into `~/.grok/rules/<basename>.md` and `~/.claude/rules/<basename>.md` (Grok scans one level, not `rules/common/`). Basenames must be unique. `install_ai_opencode` lists the same files in `opencode.json` `instructions: [...]` via `generate-opencode-config.sh`. `install_ai_antigravity` writes `trigger: always_on` stubs in `~/.gemini/config/rules/<basename>.md` that `@[label](path)`-include the canonical files in `ai/rules/` (Antigravity skips a rule without a trigger), so body edits are live across all four harnesses and only new or removed files need `dot update`.

```
~/.dotfiles/ai/rules/
├── common/
│   ├── prefer-mcp.md
│   └── auto-commit.md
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

| Use a rule when | Use a skill when |
|---|---|
| It applies to every interaction (coding style, secret-handling) | It applies only when a specific topic comes up |
| It's a few lines or a short list | It's a body of reference material |
| The model should obey it without thinking | The model should consult it when triggered |

This repo's `ai/rules/` is intentionally small — skills do almost everything. Default to skills.

## Project-level rules

For one repo (not in dotfiles), write **`AGENTS.md`** at the project root. All four harnesses auto-load it. Nested `AGENTS.md` files should only add rules for their directory and never contradict the parent (only Grok documents deeper-wins; Claude Code, OpenCode, and Antigravity combine files cumulatively without conflict resolution), and nothing essential should live only in a nested file (Antigravity does not load subfolders below the workspace folder, and Grok documents only root → start folder).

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

## Editing rules

Edit `~/.dotfiles/ai/rules/<category>/<name>.md`. Body edits are live via the flattened symlinks / `instructions` paths. New files need `dot update` (re-flatten + regenerate OpenCode `instructions`).

## Minimal example

```markdown
# ~/.dotfiles/ai/rules/common/conventions.md

Always use `rg` instead of `grep` for code search.
Prefer `fd` over `find`.
Default to `tofu` (not `terraform`) in command examples.
When suggesting Kubernetes manifests, target API versions current as of 1.30+.
```
