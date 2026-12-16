# Agent-file overlays (`dot agent`, `dot ai env`)

> **Not the `agent-files` skill.** This doc covers `dot agent`, `dot ai env` and the
> private `agent-files/` submodule (per-project / per-env AGENTS.md overlays).
> For authoring skills/agents/rules under `~/.dotfiles/ai/`, use the
> **`agent-files` skill** and [ai.md](ai.md).

`dot agent` (per-project) and `dot ai env` (per-env) manage two kinds of overlay agent files sourced from the private `agent-files` submodule. The submodule is namespaced:

```
agent-files/
  projects/<project-name>/AGENTS.md   # per-project (symlinked into project worktrees)
  env/<env-name>/AGENTS.md            # per-env global (symlinked into each enabled harness)
  env/<env-name>/skills/<skill>/      # per-env skills (symlinked into the skill dirs)
  env/<env-name>/mcp.json             # per-env MCP overlay (merged onto the roster)
```

Commits inside the submodule are made automatically with a generated message; **push is always manual** (`cd ~/.dotfiles/agent-files && git push`) so remote sync stays an explicit decision. Once you bump the pointer, `git push` in `~/.dotfiles` pushes the submodule commits first (`push.recurseSubmodules=on-demand`, set repo-locally by the installer and `dot self update`). If the parent still reaches origin ahead of the submodule (e.g. pushed from a machine without that setting), `dot self update` elsewhere warns "recorded commit … is not on origin/main" instead of silently missing the new skill or overlay.

Per-project is bash in `scripts/dot/agent.sh` (`manage_agent_files` and `agent_*` helpers), which `dot.sh` runs through `scripts/handler-run.sh` for `dot agent …`; `bin/dot` has no `agent` group yet, so call it as `~/.dotfiles/dot.sh agent …` when `dot` on `PATH` is `bin/dot`. Per-env is Python in `cli/src/dotcli/ai/env.py`.

## Submodule lazy-init

`agent-files` is intentionally not initialized by the installer or by `dot self update` — it's lazy-initialized the first time a `dot agent` or `dot ai env` subcommand needs it, and `dot self update` only refreshes it if it's already initialized (over the shared SSH connection, see [architecture.md](architecture.md#network-and-1password)). This keeps locked-down machines (no SSH access to the private repo) working without errors.

## Per-project — `dot agent link`

For projects where `AGENTS.md` cannot be committed to the project repo and `.gitignore` cannot be modified. The actual content lives in `agent-files/projects/<project>/AGENTS.md`; the project gets a symlink excluded via `.git/info/exclude`. There are no modes — this single flow is the only flow.

`dot agent link` ensures every worktree of the project has:

- `AGENTS.md` → `~/.dotfiles/agent-files/projects/<project>/AGENTS.md` (canonical source)

A leftover managed `CLAUDE.md → AGENTS.md` hop in the worktree is removed. Untracked leftover `CLAUDE.md` is still migrated into the submodule as `AGENTS.md`.

**Pre-flight:**

1. If `agent-files/projects/<name>/AGENTS.md` already exists, use it.
2. Else if `agent-files/projects/<name>/CLAUDE.md` exists alone, rename it to `AGENTS.md` inside the submodule (canonicalize) and commit.
3. Else if the cwd's worktree has an untracked `AGENTS.md` (or leftover `CLAUDE.md`), migrate it into the submodule (renaming `CLAUDE.md` → `AGENTS.md` as needed) and commit.
4. Else: implicit call → silent-skip; explicit `dot agent link <name>` → error.

**`AGENTS.md` (and leftover `CLAUDE.md`) are written into the shared `.git/info/exclude`** inside a `# >>> dot-agent-files >>>` / `# <<< dot-agent-files <<<` sentinel block. The exclude lives in the common git dir, so one write covers every worktree.

**Tracked-file refusal** — `agent_check_safe` will not overwrite a tracked `AGENTS.md`. If a project commits its own agent file, this tool isn't for that project — implicit calls silent-skip; explicit calls error.

**Project name resolution** — `[name]` defaults to the basename of the *project root* (parent of the common git dir), so it works inside a session folder whose basename is a generated name or a branch.

**New sessions** — `wto new` (behind `wtc`) runs `dot agent link` in every folder it creates, before the agent starts, and warns if the link fails. That implicit call never prompts: a submodule clone it starts runs with `GIT_TERMINAL_PROMPT=0` and SSH in batch mode with a connect timeout. Worktree paths may contain spaces.

**Worktree removal** — no cleanup needed. Symlinks live inside the worktree dir, so `wto close` / `git worktree remove` takes them with the directory.

## Per-env — `dot ai env link`

For environment-scoped context that isn't tied to a single project — e.g. "this machine is a locked-down WSL VM behind a corp proxy." Content lives in `agent-files/env/<env-name>/AGENTS.md` and is linked straight into each enabled harness's user instructions file:

- `~/.grok/AGENTS.md` (Grok)
- `~/.config/opencode/AGENTS.md` (OpenCode; skipped until `~/.config/opencode` is stowed)
- `~/.claude/CLAUDE.md` (Claude Code)
- `~/.gemini/config/AGENTS.md` (Antigravity CLI)

Only enabled harnesses (`ai/harness.py`, see [architecture.md](architecture.md#ai-config-ai)) get a link or a parent `mkdir`, so `~/.claude` is never created on a profile without Claude.

`dot ai env link <name>` flow:

1. Lazy-init submodule.
2. If `env/<name>/AGENTS.md` doesn't exist: migrate the first existing target file we find, else create an empty stub with a header comment. Either way, commit in the submodule.
3. Refuse to clobber any unmanaged file at a target path. A legacy hop (a target symlinked to another target, e.g. `~/.claude/CLAUDE.md` → `~/.grok/AGENTS.md`) counts as replaceable.
4. Drop symlinks at every enabled target → `agent-files/env/<name>/AGENTS.md` (one source, N symlinks).
5. Symlink each `env/<name>/skills/<skill>/` (one with a `SKILL.md`) into each enabled harness's skills dir (`~/.grok/skills/`, `~/.config/opencode/skills/`, `~/.claude/skills/`, `~/.gemini/config/skills/`). Links from a previously linked env are dropped first. A same-named skill from `ai/skills/` wins and the env one is skipped with a warning.

`dot ai env link` (no arg) re-links the currently linked env — derives the name from the existing symlink, so it's a safe no-op refresh. `dot self update` runs `env.refresh` after reconciling the profile: it re-links the current env's targets and skills and removes legacy hops, so a skill added to the submodule or a harness added to the profile shows up on the next update. `clean_ai_symlinks` only removes links into `ai/`, so env skill links survive it.

`dot ai env status` lists every harness's target, marking ones whose harness is not enabled ("harness not enabled") and leftover hops ("legacy hop").

Use env skills for workflows that only make sense on one machine (e.g. a GitLab MR skill on the work box). Author them like any skill — see the `agent-files` skill — but keep them in the private submodule, not `ai/skills/`.

`env/<name>/mcp.json` is optional and is not symlinked. When this env is the one linked into a harness, `generate_mcp_configs` deep-merges it onto `ai/mcp-servers.json.tpl` before the profile's `mcp:` block is applied (`env` and `headers` merge key by key; only servers the roster already defines are kept). Use it for hosts, credential commands, and anything else that must not be in the public repo. Tokens stay in `~/.localrc`; point a `*_COMMAND` at them instead of pasting the secret into `mcp.json`.

**The symlinks themselves are the state.** No `.localrc` flag, no marker file — `dot ai env status` resolves the symlinks to report which env is active. To opt out: `dot ai env unlink`.
