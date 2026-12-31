# Agent Guidelines for Dotfiles Repository

Guidelines for AI coding agents working in this personal dotfiles repo. Manages shell configs, dev tool setups, Omarchy desktop configs, and system bootstrapping for macOS, Linux (incl. Omarchy/Arch), and Windows (PowerShell WSL bootstrap).

## Repository Overview

**Location:** production checkout at `~/.dotfiles/`; changes are made in a worktree or plain clone (rule 10). **Primary languages:** Python (the `dot` CLI in `cli/`), Bash, YAML (`manifest.yaml`, `profiles/*.yaml`), configuration files.

**Key components:**
- Shell configs: `.commonrc` (cross-platform Bash 5+ with `lumos`), `.bashrc` (reference only — never symlinked). Whenever a conversation touches `lumos` (even for design discussion), locate the local `christian-deleon/lumos` checkout, **read its `AGENTS.md` first** before answering or planning, and work directly there (running `just check && just install-local`) rather than asking the user to open a separate session.
- Omarchy desktop: personal Hypr/Omarchy overlays via handlers; other app configs via GNU Stow + omadot (alacritty, btop, lazygit, nvim, tmux, starship, …)
- AI config: `ai/` (skills, agents, hooks, rules); MCP roster at `ai/mcp-servers.json.tpl`. Claude Code, Grok, OpenCode, Antigravity CLI (`agy`) and Topsoil are peers, each installed straight from `ai/` (`cli/src/dotcli/ai/`); never make one harness read another's tree. The profile's `items` pick the harnesses (Claude Code must never be on `wsl-work`), its `mcp:` block is the only source of enabled MCP servers, and `ai.default` sets `AI_TOOL`. A project can override that default with `dot project harness`. Models live only in `ai/models.yaml` (per job, per harness; profile `models:` overrides): agents set `job:` and skills name jobs, never a model. See [docs/ai.md](docs/ai.md).
- Package + config management: `manifest.yaml` + `profiles/*.yaml` + the `dotcli` engine in `cli/` (run through `bin/dot`; layout in [docs/architecture.md](docs/architecture.md)) + the bash handlers in `scripts/handlers/*.sh`. `install.sh` is only the bootstrap; `dot.sh` is a temporary shim mapping old command names to `bin/dot`.
- Desired absences for retired tools: `tombstones.yaml` (applied by `apply_tombstones` on `dot self update` / install)
- Windows bootstrap: `windows/bootstrap.ps1`

## Core principles (read first)

1. **Source into, never replace.** `~/.bashrc` is system-owned (Omarchy/Ubuntu/etc.). The installer injects `source ~/.commonrc`; we never symlink `.bashrc`. The same rule applies to `~/.config/hypr` and `~/.config/omarchy` — Omarchy owns those directories; this repo only copies personal overlays in. Machine-specific config goes in untracked `~/.localrc`.
2. **Most `~/.config/<tool>/` is managed via omadot/Stow.** Exceptions: `hypr` and `omarchy` (handlers). See "CRITICAL" section below.
3. **Idempotent.** Every install module must be safe to re-run and change nothing when nothing is missing: leave links that are already right alone, check before stowing, clean stale symlinks. Record each on-disk change (`note_change` in bash handlers, the change recorder in `core/changes.py` in Python); it feeds the `dot self update` summary, and a clean second run prints "No changes".
4. **OS-aware.** Detect with `$OSTYPE` and `requires:` predicates. Supports macOS, Omarchy/Arch, Ubuntu/Pop!_OS, Debian, and headless Amazon Linux 2023 (dnf; no stow, so stow packages are symlinked directly). Omarchy is documented heavily because of its unique integration points — that does **not** mean the user is on Omarchy. Always check the actual environment.
5. **Privacy.** Never commit secrets, tokens, or credentials.
6. **Persist OS settings in the repo.** When you change an Omarchy/Hyprland default or a hardware-specific setting, put it in a tracked file that the installer applies. Don't leave it only in `~/.config` or a live IPC call. Omarchy shell settings (`~/.config/omarchy/shell.json`: idle timings, plugin settings such as `omarchy-shell lock setBlankDelay`) go in `omarchy/shell.overlay.json`, which is merged by key; plugin entries are matched by `id`. After changing a setting live, copy it into the overlay as well. If a setting has no tracked home yet, add one or ask the user.
7. **bash 3.2.** `install.sh`, `dot.sh`, `bin/dot`, `scripts/*.sh` and `scripts/handlers/*` run under macOS `/bin/bash`: no `mapfile`, `declare -A`, `local -n`, `${x,,}`, `[[ -v`, `wait -n`; jq 1.6 features only.
8. **No TDD for shell and config.** Do not add tests, a test runner, or a red/green cycle for shell or config. Prove changes by running the real command (`bash -n`, `bin/dot`, `claude mcp list` / `grok mcp doctor`, a new shell). Leave existing `ai/scripts/test_*.py` files alone unless asked. Python under `cli/` is the exception: its pytest suite runs in `check.sh`, and tests go test-first with the code they cover.
9. **Public repo: private submodule bumps get vague messages.** This repo is public; `agent-files` is private (work-specific). When you commit a bump of that pointer, use exactly `chore(agent-files): bump overlay`. No body, and never what the overlay change was about: no tools, services, employer or project names, or workflows. Applies to any commit message touching a private submodule, and to PR titles and descriptions.
10. **`~/.dotfiles` is production; work anywhere else.** Never edit, commit or switch branches in `~/.dotfiles`. Make every change on its own branch, like any other project, in this repo's clone in the projects folder: a `dot wt` worktree of a bare project, or a plain clone (what Grok Build and OpenCode Desktop open) or one of its worktrees. Don't assume which; `dot project where` says. It reaches `origin/main` only through a reviewed merge request (`.agents/profile.md`), and goes live when `dot self update` pulls it into `~/.dotfiles`. `install.sh` refuses to run from a worktree, and `bin/dot` acts on the checkout it lives in: check work with `bash scripts/check.sh`, or run the worktree's `bin/dot` with a scratch `HOME`. Exception: `dot project` and `/onboard` write the private `agent-files` submodule in production; worktrees don't check out submodules. What `dot` commits there it pushes, along with a pointer bump straight to `origin/main`.

## Agent context (`ai/`): what goes where

`ai/` was rebuilt from the record of how the user actually works with agents across the harnesses. Keep every change in this shape so it doesn't drift back.

| Kind of guidance | Home | Why |
|---|---|---|
| Must never happen without the user | `ai/rules/common/boundaries.md`, plus a hook where one already exists | Can't depend on a skill being loaded |
| Applies to nearly every task | a rule in `ai/rules/common/` | There is no topic for an agent to recognize, and agents skip skills for work they think they already know |
| Applies when a file type, tool or command shows up | a skill, listed in the `tools` rule's "load the skill" line | A description alone gets it loaded in Grok, but rarely in the other harnesses |
| Steps for a formal act (commit, issue, merge request) | a skill | Agents load these reliably |
| Help the user asks for in plain words (status, explain) | a skill the agent may load, named from a rule | Remembering the exact command is what fails |
| A tool only the user knows when to run | a skill with `disable-model-invocation: true` | |
| A fact about one project | that project's `AGENTS.md` or profile | |

- **Defaults are visible actions.** A rule tells the agent to do something you can see: say how it read the request, show the run, mark what it checked versus assumed. Attitudes ("be careful", "think deeply") didn't change behavior in the record; don't add them.
- **One home per principle.** A skill or agent applies a rule to its own task and names it; it doesn't restate it. Before adding a line anywhere in `ai/`, search for one that already says it.
- **Rules are grouped by the moment in a task:** `read-the-request`, `facts-first`, `plans`, `build-it-right`, `done-means-verified`, `talk-like-a-human`, `boundaries`, `git-flow`, `tools`, `code-and-docs`, `agent-context`. A new line joins the group for its moment; a new file needs a moment none of them covers.
- **Budget.** The rules stay near 3,300 words (`wc -w ai/rules/*/*.md`). To add, trim or fold first. Procedures, environment facts and long rationale go in skills or docs.
- **The same intent on every harness.** Write it once in the shared files (`ai/rules`, `ai/skills`, `ai/agents`). Harness-specific wiring (frontmatter keys, hooks, plugins) is added only where the shared text measurably fails in that harness, and is never the only home of an instruction.
- **A correction that repeats is a missing default, but fix it without adding.** Work down this list and stop at the first step that fixes it: (1) find the line that should have caught it and say why it didn't; (2) remove whatever teaches the wrong behavior; (3) reword that existing line; (4) hand it to a tool that fails loudly (a linter, `check.sh`); (5) add a line, naming what is cut to pay for it. Fix the rule it belongs to rather than adding a skill. A skill the user keeps asking for in plain words should be loadable by the agent.
- **Skills hold choices, not snapshots.** A technology skill carries the user's choices among valid options and the checks to run before calling the work done. No version numbers, tutorials or syntax reference: the registry, the docs and the linter stay current and a skill doesn't. `ansible` and `terraform` have this shape; the other technology skills are not converted yet.
- **Measure, don't guess.** `python3 -I ai/scripts/agent_context_usage.py --help` reads the local session stores of the harnesses it knows and reports how often each skill was in context when its files were edited. Run it before and after a change that is meant to alter behavior. `/agent-audit` runs the full audit (every instruction and correction since the last one, tagged by subagents) and proposes changes; run it every few weeks.

## Files symlinked to $HOME

| File | Notes |
|------|-------|
| `.commonrc` | Core config — sourced from `~/.bashrc` across Linux, WSL, and macOS |
| `.aliases` | Personal aliases |
| `.functions` | Loader that sources `~/.dotfiles/functions.d/*.sh` |
| `functions.d/*.sh` | Topic fragments (general, kubernetes, flux, aws, git, sudo, tmux, …) — not symlinked, sourced from the repo by the loader |
| `completions.d/*.sh` | Tab-completion fragments — not symlinked, sourced from the repo by a loop in `.commonrc`. See [docs/common-operations.md](docs/common-operations.md) |
| `.gitconfig.dotfiles` → `~/.gitconfig` | Shared git config |

Not symlinked: `~/.bashrc` (system-owned), `~/.ssh/config` (generated by `dot self install`).
Not tracked (machine-specific): `~/.localrc`, `~/.gitconfig.local`.

## Omadot stow packages

| Package | Path in dotfiles |
|---------|------------------|
| `alacritty`, `btop`, `k9s`, `lazygit`, `lumos`, `makima`, `nvim`, `opencode`, `tmux` | `<pkg>/.config/<pkg>/` |
| `starship` | `starship/.config/starship.toml` (single-file package) |

## Build / Test / Run

```bash
# All checks (ruff, pyright, pytest, dot self check, bash -n, descriptions, shellcheck)
bash scripts/check.sh

# Install / manage
./install.sh                          # Bootstrap uv + bin/dot, then dot self install
./install.sh --profile <name>         # No picker; runs without a terminal
dot self install [<name>...] [--dry-run]  # Picker, or install specific items; --dry-run shows the plan
dot self update [--dry-run]           # Pull + submodules + cleanup + reconcile active profile + AI refresh
dot self profile list | show | use <name>
dot self lumos [disable|enable]       # skip or restore Lumos for the active profile
dot self doctor                       # Read-only health report
dot project link [name]               # See docs/dot-agent.md
omadot put <pkg>                      # Stow a config (never `--all`)
```

## Documentation requirements

When you change behavior, also update: `README.md` (high-level), `docs/functions.md`, `docs/aliases.md`, this file if architecture/conventions change. Keep docs concise and use practical examples for complex functions.

## Testing checklist

Before committing:

- [ ] `bash scripts/check.sh` passes (ruff, pyright and pytest in `cli/`; `bin/dot self check` schemas for the manifest, profiles, tombstones and `ai/models.yaml`; `bash -n` on every script; descriptions; shellcheck on `install.sh`, `dot.sh`, `bin/dot`, `scripts/*.sh`, `scripts/handlers/*.sh`)
- [ ] `source .functions && <function-name>` works; aliases work in new shell
- [ ] New aliases/functions evaluated for `HISTIGNORE` in `.commonrc` — add high-frequency, low-recall-value ones (navigation, list/status, fire-and-forget toggles, picker/AI launchers). A **bare** pattern (`name`) only filters the no-arg form and keeps `name <args>` recallable; use `name *` (or escaped `\&\&` for compounds) only when the args themselves are noise. Don't add mutating commands you'd want for audit/repeat.
- [ ] Every `config.handler` references a function in `scripts/handlers/*.sh` or a Python handler in `engine/handlers.py`
- [ ] A tool with no package on some host gets an `install.release` entry (and `install.check` when it has no command on `PATH`); add a `scripts/tools/install-*.sh` only for a custom upstream installer. See [docs/manifest.md](docs/manifest.md)
- [ ] Tombstone path names are single segments only
- [ ] New stow packages are declared in `manifest.yaml` (`config.type: stow`) AND follow `<dir>/.config/<dir>/` layout. Do not add `hypr` or `omarchy` as stow packages.
- [ ] No hardcoded personal info (use `.gitconfig.local`, `.localrc`)
- [ ] No hardcoded OS-specific paths (use `$OSTYPE` detection)
- [ ] Documentation updated
- [ ] Changes under `ai/` follow "Agent context: what goes where", and the rules stay within their word budget

## Docs index — load when relevant

- [docs/architecture.md](docs/architecture.md) — installer flow, omadot mechanics, Omarchy specifics, SSH, submodules, AI config plumbing, methodologies. **Load when changing how the installer or config plumbing works.**
- [docs/common-operations.md](docs/common-operations.md) — step-by-step for adding aliases / functions / manifest items / app configs and for modifying the `dot` CLI / `install.sh` / bash handlers / `.commonrc`. **Load when doing any of those.**
- [docs/shell-style.md](docs/shell-style.md) — shell script standards and naming conventions. **Load when writing shell.**
- [docs/windows-bootstrap.md](docs/windows-bootstrap.md) — `windows/bootstrap.ps1` internals. **Load only when editing the Windows bootstrap.**
- [docs/dot-agent.md](docs/dot-agent.md) — `dot project` and `dot ai env` (per-project and per-env AGENTS.md overlays). **Load only when editing `cli/src/dotcli/projects/`, `cli/src/dotcli/ai/env.py` or related.** Not the same as the `agent-files` skill (authoring under `ai/`).
- [docs/manifest.md](docs/manifest.md) — `manifest.yaml` schema reference
- [docs/profiles.md](docs/profiles.md) — `profiles/*.yaml` schema reference
- [docs/tombstones.md](docs/tombstones.md) — desired-state absences for retired tools. **Load when retiring an item or changing update cleanup.**
- [docs/ai.md](docs/ai.md) — how to add agents, commands, skills, rules
- [docs/recall.md](docs/recall.md) — `dot recall`: what is exported, per-project config, refresh and privacy. **Load when editing `cli/src/dotcli/recall/`.**
- [docs/functions.md](docs/functions.md), [docs/aliases.md](docs/aliases.md) — full reference for shell functions and aliases
- [docs/tmux.md](docs/tmux.md) — the user's tmux cheat sheet. **Update it in the same change as any key binding, mouse or status bar change in `tmux/.config/tmux/`.**

## Important reminders

- **Personal repo** — changes reflect personal preferences
- **Backup first** — the installer backs up replaced files to `~/dotfiles_backup`
- **Test before push** — validate in safe environment
- **Stow-aware** — never use `omadot put --all` (would try to stow `brew/`, `scripts/`, `docs/`, etc.)

## CRITICAL: How app configs are managed

**Most `~/.config/<tool>/` configs are managed via omadot (GNU Stow). Never create or edit those directly in `~/.config/`.**

**Exceptions — Omarchy owns the directory:** `~/.config/hypr` and `~/.config/omarchy` are real directories (not stow symlinks). Personal files live in the repo and are **copied** in by `install_hypr_config` / `install_omarchy_config`:

| Yours (tracked) | Lands on disk |
|-----------------|---------------|
| `hypr/overlays/*.lua` | `~/.config/hypr/` |
| `hypr/scripts/{monitor-setup,monitor-listener,screen-rescue,square-tile-toggle}.sh` | `~/.config/hypr/` |
| `omarchy/.config/omarchy/themes/<name>` | `~/.config/omarchy/themes/<name>` (symlink) |
| `omarchy/.config/omarchy/branding/` | `~/.config/omarchy/branding/` |
| `omarchy/.config/omarchy/extensions/` | `~/.config/omarchy/extensions/` |
| `omarchy/hooks/post-update.d/reapply-desktop-overlays` | same path under `~/.config/omarchy/` |
| `omarchy/shell.overlay.json` | merged into `~/.config/omarchy/shell.json` (keys only; never replaces the file) |
| `omarchy/systemd/<unit>.d/*.conf` | `~/.config/systemd/user/<unit>.d/` (drop-ins, e.g. Dropbox waits for the bar's tray) |

Do **not** `omadot put hypr` or `omadot put omarchy`. Do **not** commit files just because they appeared under `~/.config/hypr` or `~/.config/omarchy` after an Omarchy update. Stock templates stay in `/usr/share/omarchy/config/`. `omarchy refresh hyprland` is safe; `dot self update` / the post-update hook re-applies overlays.

When asked to add or update a config for any **other** tool:

1. **Create the file in your worktree** at `<tool>/.config/<tool>/<file>`
2. **Add a manifest entry** to `manifest.yaml` with `config.type: stow` (see [docs/manifest.md](docs/manifest.md))
3. **Add to relevant profiles** (`profiles/*.yaml` → `items:` list) for machines that should install it
4. **Commit** the new/updated files: `<tool>/`, `manifest.yaml`, modified profiles
5. **Stow it** once it lands: `dot self update` (or `omadot put <tool>`) creates the symlink `~/.config/<tool>` → `~/.dotfiles/<tool>/.config/<tool>/`

Structure for stow packages:
```
~/.dotfiles/<tool>/.config/<tool>/   ← files live here (tracked by git)
~/.config/<tool>                     ← symlink created by omadot put
manifest.yaml                        ← declares the item (config.type: stow)
profiles/*.yaml                      ← profiles that include the item
```

**Do NOT:**
- Write files directly to a **stowed** `~/.config/<tool>/` — they won't be tracked
- Use `omadot get` at all: it writes into production `~/.dotfiles`. To import an existing config, copy it into your worktree (see [docs/common-operations.md](docs/common-operations.md))
- Use `omadot put --all`
- Skip the manifest entry — the installer does not auto-discover stow packages from the filesystem

For mechanics of how stowing, stale-symlink cleanup, and special-handler configs work, see [docs/architecture.md](docs/architecture.md).
