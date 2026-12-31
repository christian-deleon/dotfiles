# Agent-file overlays (`dot project`, `dot ai env`)

> **Not the `agent-files` skill.** This doc covers the private `agent-files/` submodule
> and the overlays `dot project` and `dot ai env` link from it. For authoring
> skills/agents/rules under `~/.dotfiles/ai/`, use the **`agent-files` skill** and [ai.md](ai.md).

Usage and exit codes are in `dot project --help` and `dot ai env --help`. This page covers what the help does not: where things live and how the links behave. Code: `cli/src/dotcli/projects/` (per-project), `cli/src/dotcli/ai/env.py` (per-env), `cli/src/dotcli/core/agentfiles.py` (the submodule).

## Layout

```
agent-files/
  projects/<project>/AGENTS.md    # per-project, linked into every worktree
  projects/<project>/profile.md   # the project profile /onboard writes for an overlay or work project
  projects/<project>/harness      # the harness tav, wtc and wta launch in this project
  projects/<project>/sandbox/     # the project's sandbox config
  env/<env>/AGENTS.md             # per-env, linked into each enabled harness
  env/<env>/skills/<skill>/       # per-env skills, linked into the skill dirs
  env/<env>/mcp.json              # per-env MCP overlay (merged onto the roster)
```

`<project>` is the basename of the project root: the folder holding the shared git dir (a bare project's root) or a clone's top folder, so it is the same from every session folder. `DOT_AGENT_FILES` points everything at another checkout (tests, scratch runs); the default is `~/.dotfiles/agent-files`, also from a worktree, because worktrees do not check out submodules.

**What `dot` commits, it also pushes**, then commits the new submodule pointer as `chore(agent-files): bump overlay` on top of the dotfiles `origin/main` and pushes that. The commit is built beside the `~/.dotfiles` index, so nothing else there goes with it; `~/.dotfiles` itself only moves when that commit is all it lacks, otherwise `dot self update` brings it. A failed push warns, and `DOT_AGENT_FILES` checkouts never touch the dotfiles.

Edits you make to the overlay files yourself are not committed for you. Once you commit them and bump the pointer by hand, `git push` in `~/.dotfiles` pushes the submodule commits first (`push.recurseSubmodules=on-demand`, set repo-locally by the installer and `dot self update`). If the parent still reaches origin ahead of the submodule, `dot self update` elsewhere warns "recorded commit … is not on origin/main" instead of silently missing the overlay.

**Lazy init.** Neither the installer nor `dot self update` clones `agent-files`; the first command that needs it does, and `dot self update` refreshes it only once it exists. Locked-down machines without SSH access to the private repo keep working. The implicit `dot project link` that `dot wt new` runs clones with `GIT_TERMINAL_PROMPT=0` and SSH in batch mode, so it never prompts.

## Per-project harness

`dot project harness [TOOL]` stores the harness `tav`, `wtc` and `wta` launch in this project. The file is one harness name (`topsoil`, `grok`, …). Without a file, launches use `AI_TOOL`. A worktree that already saved a harness in `ai-launch` keeps that harness. See [ai.md](ai.md).

## Per-project links

For projects that cannot commit `AGENTS.md` or change `.gitignore`. Every worktree gets `AGENTS.md` → `agent-files/projects/<project>/AGENTS.md`.

- **Exclude block.** `AGENTS.md` and `CLAUDE.md` are listed in the shared `.git/info/exclude` between `# >>> dot-agent-files >>>` and `# <<< dot-agent-files <<<`. The file lives in the common git dir, so one write covers every worktree; `unlink` removes the block.
- **Managed links** are links into `agent-files`, plus the relative `CLAUDE.md → AGENTS.md` hop older versions made; `link` removes that hop. Anything else, tracked or not, is never replaced.
- **Adopting files.** A lone `CLAUDE.md` in the entry is renamed to `AGENTS.md`; with no entry, an untracked `AGENTS.md` (or `CLAUDE.md`) in the calling worktree moves in. Both are committed in `agent-files`.
- **Worktree removal** needs no cleanup: the links live inside the worktree folder.

## Per-env links

For machine-scoped context ("this machine is a locked-down WSL VM behind a proxy"). `env/<env>/AGENTS.md` is linked straight into each enabled harness's user instructions file: `~/.grok/AGENTS.md`, `~/.config/opencode/AGENTS.md` (skipped until `~/.config/opencode` is stowed), `~/.claude/CLAUDE.md`, `~/.gemini/config/AGENTS.md`, `~/.topsoil/AGENTS.md` (plus rendered to `~/.cursor/rules/dot-ai-env.mdc` with `alwaysApply: true` when `grok` is enabled and `~/.cursor` exists, since the Grok Build desktop app's Cursor host does not read `~/.grok/AGENTS.md` by default). Only enabled harnesses get a link or a parent folder, so `~/.claude` is never created on a profile without Claude.

- **The symlinks are the state.** No flag or marker file records the linked env; `dot ai env status` resolves the links.
- **Legacy hops** (one harness file linked to another, e.g. `~/.claude/CLAUDE.md` → `~/.grok/AGENTS.md`) count as replaceable.
- **Skills.** Each `env/<env>/skills/<skill>/` with a `SKILL.md` is linked into every enabled harness's skills dir. A same-named skill from `ai/skills/` wins. Use env skills for workflows that only make sense on one machine; author them like any skill, but keep them in the private submodule.
- **Refresh.** `dot self update` re-links the current env's targets and skills and removes legacy hops, so a skill added to the submodule or a harness added to the profile shows up on the next update. `clean_ai_symlinks` only removes links into `ai/`, so env links survive it.
- **`mcp.json`** is not linked. When its env is linked, MCP generation deep-merges it onto `ai/mcp-servers.json.tpl` before the profile's `mcp:` block (`env` and `headers` merge key by key; only servers the roster defines are kept). Use it for hosts and credential commands that must not be public; point a `*_COMMAND` at a token in `~/.localrc` instead of pasting the secret.
