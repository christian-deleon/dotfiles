# Agent Guidelines for Dotfiles Repository

Guidelines for AI coding agents working in this personal dotfiles repo. Manages shell configs, dev tool setups, Omarchy desktop configs, and system bootstrapping for macOS, Linux (incl. Omarchy/Arch), and Windows (PowerShell WSL bootstrap).

## Repository Overview

**Location:** production checkout at `~/.dotfiles/`; changes are made in worktrees (rule 10). **Primary languages:** Bash, YAML (`manifest.yaml`, `profiles/*.yaml`), configuration files.

**Key components:**
- Shell configs: `.commonrc` (cross-platform Bash 5+ with `lumos`), `.bashrc` (reference only — never symlinked). Whenever a conversation touches `lumos` (even for design discussion), locate the local `christian-deleon/lumos` checkout, **read its `AGENTS.md` first** before answering or planning, and work directly there (running `just check && just install-local`) rather than asking the user to open a separate session.
- Omarchy desktop: personal Hypr/Omarchy overlays via handlers; other app configs via GNU Stow + omadot (alacritty, btop, lazygit, nvim, tmux, starship, …)
- AI config: `ai/` (skills, agents, hooks, rules); MCP roster at `ai/mcp-servers.json.tpl`. Claude Code, Grok, OpenCode and Antigravity CLI (`agy`) are peers, each installed straight from `ai/` (`scripts/handlers/ai*.sh`); never make one harness read another's tree. The profile's `items` pick the harnesses (Claude Code must never be on `wsl-work`), its `mcp:` block is the only source of enabled MCP servers, and `ai.default` sets `AI_TOOL`. Models live only in `ai/models.yaml` (per job, per harness; profile `models:` overrides): agents set `job:` and skills name jobs, never a model. See [docs/ai.md](docs/ai.md).
- Package + config management: `manifest.yaml` + `profiles/*.yaml` + `scripts/lib.sh` (loader for `scripts/lib/*.sh`, layout in [docs/architecture.md](docs/architecture.md#library--scriptslibsh)) + `scripts/handlers/*.sh`. `install.sh` is only the bootstrap; `dot.sh` never sources it.
- Desired absences for retired tools: `tombstones.yaml` (applied by `apply_tombstones` on `dot update` / install)
- Windows bootstrap: `windows/bootstrap.ps1`

## Core principles (read first)

1. **Source into, never replace.** `~/.bashrc` is system-owned (Omarchy/Ubuntu/etc.). `install.sh` injects `source ~/.commonrc`; we never symlink `.bashrc`. The same rule applies to `~/.config/hypr` and `~/.config/omarchy` — Omarchy owns those directories; this repo only copies personal overlays in. Machine-specific config goes in untracked `~/.localrc`.
2. **Most `~/.config/<tool>/` is managed via omadot/Stow.** Exceptions: `hypr` and `omarchy` (handlers). See "CRITICAL" section below.
3. **Idempotent.** Every install module must be safe to re-run and change nothing when nothing is missing: leave links that are already right alone, check before stowing, clean stale symlinks. Record each on-disk change with `note_change` (it feeds the `dot update` summary; a clean second run prints "No changes").
4. **OS-aware.** Detect with `$OSTYPE` and `requires:` predicates. Supports macOS, Omarchy/Arch, Ubuntu/Pop!_OS, Debian, and headless Amazon Linux 2023 (dnf; no stow, so stow packages are symlinked directly). Omarchy is documented heavily because of its unique integration points — that does **not** mean the user is on Omarchy. Always check the actual environment.
5. **Privacy.** Never commit secrets, tokens, or credentials.
6. **Persist OS settings in the repo.** When you change an Omarchy/Hyprland default or a hardware-specific setting, put it in a tracked file that the installer applies. Don't leave it only in `~/.config` or a live IPC call. Omarchy shell settings (`~/.config/omarchy/shell.json`: idle timings, plugin settings such as `omarchy-shell lock setBlankDelay`) go in `omarchy/shell.overlay.json`, which is merged by key; plugin entries are matched by `id`. After changing a setting live, copy it into the overlay as well. If a setting has no tracked home yet, add one or ask the user.
7. **bash 3.2.** `install.sh`, `dot.sh`, `scripts/lib*`, `scripts/handlers/*` and `scripts/dot/*` run under macOS `/bin/bash`: no `mapfile`, `declare -A`, `local -n`, `${x,,}`, `[[ -v`, `wait -n`; jq 1.6 features only.
8. **No TDD.** Do not add tests, a test runner, or a red/green cycle. Prove changes by running the real command (`bash -n`, `dot`, `claude mcp list` / `grok mcp doctor`, a new shell). Leave existing `ai/scripts/test_*.py` files alone unless asked.
9. **Public repo: private submodule bumps get vague messages.** This repo is public; `agent-files` is private (work-specific). When you commit a bump of that pointer, use exactly `chore(agent-files): bump overlay`. No body, and never what the overlay change was about: no tools, services, employer or project names, or workflows. Applies to any commit message touching a private submodule, and to PR titles and descriptions.
10. **`~/.dotfiles` is production; work in worktrees.** Never edit, commit or switch branches in `~/.dotfiles`. Make every change in a `wto` worktree of this repo's clone in the projects folder, on its own branch, like any other project. It reaches `origin/main` only through a reviewed merge request (`.agents/profile.md`), and goes live when `dot update` pulls it into `~/.dotfiles`. `dot.sh` and `install.sh` refuse to run from a worktree: check work there with `bash scripts/check.sh`, or try it with `DOTFILES_DIR=<worktree>` and a scratch `HOME`. Exception: `dot agent` and `/onboard` write the private `agent-files` submodule in production; worktrees don't check out submodules.

## Files symlinked to $HOME

| File | Notes |
|------|-------|
| `.commonrc` | Core config — sourced from `~/.bashrc` across Linux, WSL, and macOS |
| `.aliases` | Personal aliases |
| `.functions` | Loader that sources `~/.dotfiles/functions.d/*.sh` |
| `functions.d/*.sh` | Topic fragments (general, kubernetes, flux, aws, git, sudo, tmux, …) — not symlinked, sourced from the repo by the loader |
| `completions.d/*.sh` | Tab-completion fragments — not symlinked, sourced from the repo by a loop in `.commonrc`. See [docs/common-operations.md](docs/common-operations.md) |
| `.gitconfig.dotfiles` → `~/.gitconfig` | Shared git config |

Not symlinked: `~/.bashrc` (system-owned), `~/.ssh/config` (generated by `install.sh`).
Not tracked (machine-specific): `~/.localrc`, `~/.gitconfig.local`.

## Omadot stow packages

| Package | Path in dotfiles |
|---------|------------------|
| `alacritty`, `btop`, `k9s`, `lazygit`, `lumos`, `makima`, `nvim`, `opencode`, `tmux` | `<pkg>/.config/<pkg>/` |
| `starship` | `starship/.config/starship.toml` (single-file package) |

## Build / Test / Run

```bash
# All checks (bash -n, descriptions, YAML parses, shellcheck on the installer core)
bash scripts/check.sh

# Install / manage
./install.sh                          # Interactive: pick profile or items manually
./install.sh --profile <name>         # No picker; runs without a terminal
dot install [<name>...]               # Picker, or install specific items
dot update                            # Pull + submodules + cleanup + reconcile active profile + AI refresh
dot profile list | show | use <name>
dot agent link [name]                 # See docs/dot-agent.md
omadot put <pkg>                      # Stow a config (never `--all`)
```

## Documentation requirements

When you change behavior, also update: `README.md` (high-level), `docs/functions.md`, `docs/aliases.md`, this file if architecture/conventions change. Keep docs concise and use practical examples for complex functions.

## Testing checklist

Before committing:

- [ ] `bash scripts/check.sh` passes (syntax for every script, descriptions, YAML parses for the manifest, profiles, tombstones and `ai/models.yaml`, shellcheck on `install.sh`, `dot.sh`, `scripts/lib/`)
- [ ] `source .functions && <function-name>` works; aliases work in new shell
- [ ] New aliases/functions evaluated for `HISTIGNORE` in `.commonrc` — add high-frequency, low-recall-value ones (navigation, list/status, fire-and-forget toggles, picker/AI launchers). A **bare** pattern (`name`) only filters the no-arg form and keeps `name <args>` recallable; use `name *` (or escaped `\&\&` for compounds) only when the args themselves are noise. Don't add mutating commands you'd want for audit/repeat.
- [ ] Every `config.handler` references a function in `scripts/handlers/*.sh`
- [ ] A tool with no package on some host gets an `install.release` entry (and `install.check` when it has no command on `PATH`); add a `scripts/tools/install-*.sh` only for a custom upstream installer. See [docs/manifest.md](docs/manifest.md)
- [ ] Tombstone path names are single segments only
- [ ] New stow packages are declared in `manifest.yaml` (`config.type: stow`) AND follow `<dir>/.config/<dir>/` layout. Do not add `hypr` or `omarchy` as stow packages.
- [ ] No hardcoded personal info (use `.gitconfig.local`, `.localrc`)
- [ ] No hardcoded OS-specific paths (use `$OSTYPE` detection)
- [ ] Documentation updated

## Docs index — load when relevant

- [docs/architecture.md](docs/architecture.md) — installer flow, omadot mechanics, Omarchy specifics, SSH, submodules, AI config plumbing, methodologies. **Load when changing how the installer or config plumbing works.**
- [docs/common-operations.md](docs/common-operations.md) — step-by-step for adding aliases / functions / manifest items / app configs and for modifying `install.sh` / `dot.sh` / `.commonrc`. **Load when doing any of those.**
- [docs/shell-style.md](docs/shell-style.md) — shell script standards and naming conventions. **Load when writing shell.**
- [docs/windows-bootstrap.md](docs/windows-bootstrap.md) — `windows/bootstrap.ps1` internals. **Load only when editing the Windows bootstrap.**
- [docs/dot-agent.md](docs/dot-agent.md) — `dot agent` (per-project and per-env AGENTS.md overlays). **Load only when editing `scripts/dot/agent.sh` or related.** Not the same as the `agent-files` skill (authoring under `ai/`).
- [docs/manifest.md](docs/manifest.md) — `manifest.yaml` schema reference
- [docs/profiles.md](docs/profiles.md) — `profiles/*.yaml` schema reference
- [docs/tombstones.md](docs/tombstones.md) — desired-state absences for retired tools. **Load when retiring an item or changing update cleanup.**
- [docs/ai.md](docs/ai.md) — how to add agents, commands, skills, rules
- [docs/sandbox.md](docs/sandbox.md) — `wto sandbox`, kits, tiers, the host bridge. **Load when changing `sbx/` or the sandbox code in `bin/wto`.** Never mount host files with secrets (`~/.dotfiles`, harness configs, `opencode.json`) into a sandbox; it gets wto's export.
- [docs/functions.md](docs/functions.md), [docs/aliases.md](docs/aliases.md) — full reference for shell functions and aliases
- [docs/tmux.md](docs/tmux.md) — the user's tmux cheat sheet. **Update it in the same change as any key binding, mouse or status bar change in `tmux/.config/tmux/`.**

## Important reminders

- **Personal repo** — changes reflect personal preferences
- **Backup first** — `install.sh` auto-backs up to `~/dotfiles_backup`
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

Do **not** `omadot put hypr` or `omadot put omarchy`. Do **not** commit files just because they appeared under `~/.config/hypr` or `~/.config/omarchy` after an Omarchy update. Stock templates stay in `/usr/share/omarchy/config/`. `omarchy refresh hyprland` is safe; `dot update` / the post-update hook re-applies overlays.

When asked to add or update a config for any **other** tool:

1. **Create the file in your worktree** at `<tool>/.config/<tool>/<file>`
2. **Add a manifest entry** to `manifest.yaml` with `config.type: stow` (see [docs/manifest.md](docs/manifest.md))
3. **Add to relevant profiles** (`profiles/*.yaml` → `items:` list) for machines that should install it
4. **Commit** the new/updated files: `<tool>/`, `manifest.yaml`, modified profiles
5. **Stow it** once it lands: `dot update` (or `omadot put <tool>`) creates the symlink `~/.config/<tool>` → `~/.dotfiles/<tool>/.config/<tool>/`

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
