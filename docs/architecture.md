# Architecture

How the dotfiles repo is organized, installed, and integrated with the host system. Read this when you need to understand or modify the installer flow, omadot/Stow mechanics, host integration (Omarchy, SSH, submodules), or the AI config plumbing. For the bare-minimum "what's where" overview, see [../AGENTS.md](../AGENTS.md).

## Source into, never replace

The system (Omarchy, Ubuntu, macOS) owns `~/.bashrc`. Dotfiles provide customizations via `~/.commonrc` which is sourced into the system's shell config.

```
SYSTEM-OWNED (never symlinked)          DOTFILES (symlinked from ~/.dotfiles/)
─────────────────────────────           ──────────────────────────────────────
~/.bashrc (Omarchy / Ubuntu / macOS)    ~/.commonrc ─┬─ ~/.aliases
  └── source ~/.commonrc                             ├── ~/.functions ── sources ~/.dotfiles/functions.d/*.sh
                                                     └── ~/.localrc (not tracked)
```

`.bashrc` is never symlinked. The installer injects `source ~/.commonrc` into the system's existing `~/.bashrc`. Machine-specific config (`EDITOR`, secrets, env vars) goes in `~/.localrc` (not tracked).

### XDG base directories

`.commonrc` exports `XDG_CONFIG_HOME` / `XDG_DATA_HOME` / `XDG_STATE_HOME` / `XDG_CACHE_HOME` to the usual `~/.config`, `~/.local/share`, `~/.local/state`, and `~/.cache` paths when they are unset. Linux often sets these via PAM; **macOS does not**. Without them, Go tools such as k9s use `~/Library/Application Support` and ignore stowed `~/.config/<tool>` configs. Values already set (e.g. in `~/.localrc`) are left alone.

### Shell loading order

**On Linux / WSL / AL2023 (Bash 5+):**

1. `~/.bashrc` → sources host defaults (Omarchy: starship, mise, zoxide, etc.)
2. `~/.bashrc` → sources `~/.commonrc` (injected by the installer)
3. `.commonrc` → sources `.localrc`, `.aliases`, `.functions`, completions, Starship, and attaches `lumos` (`~/.local/bin/lumos.so` or `~/.local/lib/lumos/lumos.so`) unless `~/.dotfiles/.lumos-disabled` lists the active profile

**On macOS (Homebrew Bash 5+):**

1. Alacritty / tmux launches `/opt/homebrew/bin/bash -l` (`macos-bash` installs Homebrew `bash` + `bash-completion@2`)
2. `~/.bash_profile` → sources `~/.bashrc` → sources `~/.commonrc`
3. `.commonrc` → runs `brew shellenv`, then loads the exact same `.localrc`, `.aliases`, `.functions`, completions, Starship, and `lumos` stack as Linux (skipped when `.lumos-disabled` lists the active profile)

## Installer flow

`install.sh` is only the bootstrap (bash 3.2, needs git and curl): it installs uv (`scripts/bootstrap-uv.sh`), links `~/.local/bin/dot` to `bin/dot`, and runs `bin/dot self install`. `bin/dot` syncs `cli/.venv` with uv whenever the lock changes and runs the `dotcli` package (see [Engine](#engine--cli)). `dot self install` runs core config, then a **profile** or **Manual selection**.

1. **Core config** (always, `machine.core_config`): stale-link cleanup, tombstones, legacy path migration, `.commonrc`, `.aliases`, `.functions` + inject into `.bashrc` (and `.bash_profile` + minimal `.gitconfig` link on macOS), the `dot` link in `~/.local/bin` (removing a retired `~/.local/bin/wto` link), and `push.recurseSubmodules`. (`.functions` is a loader that sources `~/.dotfiles/functions.d/*.sh` directly — no separate symlink for the fragments dir.)
2. **Profile picker**: one menu showing every profile in `profiles/*.yaml` (those whose `requires:` predicates pass on the host first; the rest labeled `not detected: …` and installed with an override), with "Manual selection" appended. `./install.sh --profile <name>` skips the picker. Picking a profile runs its `core_extras:` and installs its `items:`, then writes `~/.dotfiles/.active-profile` (also when an item failed, so `dot self update` keeps reconciling it). The `ai-tool` extra runs after the items, because it picks among the installed harnesses. Manual mode shows the core-extras picker and the full item picker, but writes no profile state.

Prompts run only on a terminal (`ui.interactive`). Without one, `dot self install` with neither items nor `--profile` exits with a usage error before touching `$HOME`, manual mode refuses the same way, and `--profile` runs with no prompt at all. `dot self install --dry-run` prints the plan and changes nothing.

Schema references: [manifest.md](manifest.md) for item entries, [profiles.md](profiles.md) for profile YAMLs. Predicates are host facts in `cli/src/dotcli/engine/host.py` (`linux`, `darwin`, `wsl`, `amazonlinux`, `omarchy`, `hyprland`, `fprintd`, `sandbox`, `x86_64`, `aarch64`).

**Item kinds** (from manifest blocks):
- `tool` — `install:` block only (e.g. `docker`, `jq`)
- `config` — `config:` block only (e.g. `btop`)
- `bundle` — both blocks; picker tags with `(+ config)` (e.g. `alacritty`, `neovim`, `tmux`)

**Config types** (only two): `stow` (auto-stow from `<pkg>/.config/<pkg>/`) and `handler` (a Python handler registered in `engine/handlers.py`, or a function in `scripts/handlers/*.sh`).

**Only missing work is done.** `install_items` (`engine/install.py`) skips items already present, installs every missing package in one package-manager call (retried one by one if the batch fails), then release downloads (falling back to the item's script) and install scripts; it re-links only stow configs whose link is wrong, runs each handler and `post_install` hook once per process (`run_once`), and skips the hooks of items that failed. Details: [manifest.md](manifest.md#how-an-install-runs).

**Failed installs don't abort the rest** — `install_items` collects failures, including a missing stow package, and warns at the end; `dot self install` then exits 1.

**Backups and links:** `fs.link_file` and `install_stow_config` leave a link that already points at the right target alone. Anything they replace is copied into `~/dotfiles_backup` first; an existing backup is never overwritten (the next free `.N` suffix is used), so the first backup stays the original.

**MCP / 1Password graceful degradation:** `generate_mcp_configs` (`dotcli/ai/mcp.py`; the post-install hook for `grok`, `opencode`, and `claude`) drops any enabled MCP server whose JSON contains an unresolved `op://` reference when `op` is missing or fails to connect. The remaining keyless servers are still configured. Which servers are enabled comes from the profile's `mcp:` block ([profiles.md](profiles.md)).

## App config management (Stow + omadot)

App configs in `~/.config/` are managed via [GNU Stow](https://www.gnu.org/software/stow/) + [omadot](https://github.com/tomhayes/omadot) on all platforms:

- Configs are stored as stow packages in `~/.dotfiles/<pkg>/.config/<pkg>/`
- `omadot put <pkg>` creates directory-level symlinks: `~/.config/<pkg>` → `~/.dotfiles/<pkg>/.config/<pkg>`
- New files in `~/.config/<pkg>/` automatically appear in the repo (no re-run needed)
- Stow packages are **declared in `manifest.yaml`** with `config.type: stow` — the installer does not auto-discover them from the filesystem. Adding a new stow config requires a manifest entry. Single-file packages (e.g. `starship/.config/starship.toml`) are handled by the same dispatcher.

**Special configs** (manifest `config.type: handler`; the AI handlers are Python in `dotcli/ai/`, the rest bash in `scripts/handlers/*.sh`):
- `grok` — Grok Build config from `ai/` + `grok/.grok/` (`install_ai_grok`); MCP is merged into live `~/.grok/config.toml`
- `claude` — Claude Code config from `ai/` (`install_ai_claude`); skills/agents/rules symlink into `~/.claude/`; hooks merge into `settings.json`; MCP merges into `~/.claude.json`
- `cargo` — links `cargo/.cargo/config.toml` into `~/.cargo/config.toml` (`install_cargo_config`)
- `cargo-sweep` — links `cargo-sweep/systemd/*` into `~/.config/systemd/user` and enables `cargo-sweep-athenis.timer`, a daily `cargo sweep --maxsize 150GB` of the shared Athenis build dir (`install_cargo_sweep_timer`). Size cap, not `--time`: cargo-sweep ages files by atime, which any recursive read resets
- `recall` — installs QMD (`install-qmd.sh`) and enables `dot-recall.timer`, which refreshes the `dot recall` indexes ([recall.md](recall.md))
- `netbird` — AUR `netbird-bin` (NetBird's release build) on Arch, the `netbirdio/tap` formula on macOS, and NetBird's own installer (`install-netbird.sh`) on Amazon Linux. `install_netbird_service` enables the AUR package's `netbird@main.service` on Arch and runs `netbird service install` elsewhere. Not in the WSL or work profiles. `netbird-ui` is the tray app, on the desktop profiles only
- `ollama` — AUR `ollama-cuda13-bin` (Arch's `ollama-cuda` lags upstream releases that new models require). Copies `ollama/ollama-context.conf` to `/etc` and a drop-in that loads it after the package's `/etc/ollama.conf` (64k context, which OpenCode needs, and a GPU cache for mixture-of-experts models), then enables and starts the system `ollama.service` and turns off the draft predictor on `qwen4:35b-a3b`, which is slower with it on an 8 GB GPU (`install_ollama_service`; `ollama pull` restores it until the next run). OpenCode discovers pulled models itself; no provider block in `opencode.json.tpl`
- `windows-terminal` — WSL-side script wrapper (`install_windows_terminal_config`)
- `hypr` / `omarchy` — copy personal overlays into Omarchy-owned real directories (`install_hypr_config`, `install_omarchy_config` in `scripts/handlers/desktop.sh`)

Stow + post_install (not handlers): `opencode` (stow config + `install_ai_opencode` + `generate_mcp_configs`), `tmux` (stow under `tmux/.config/tmux/`).

**Not managed by omadot:**
- `~/.config/git/` (Omarchy-owned)
- `~/.config/hypr` and `~/.config/omarchy` (Omarchy-owned real directories; see below)

**Never use `omadot put hypr` or `omadot put omarchy`.** That would replace the real directory with a git symlink and make the next Omarchy update write into the repo.

**Never use `omadot put --all`** in this repo. It would try to stow non-package directories (`brew/`, `scripts/`, `docs/`, etc.).

**Stale-symlink cleanup (`clean_stale_links`):** when a stow package is removed from the repo, the `~/.config/<pkg>` symlink on each machine becomes a dangling pointer into `$DOTFILES_DIR/<pkg>/`. `machine.clean_stale_links` scans `~/.config/` (depth 1) and removes any symlink that resolves into `$DOTFILES_DIR/` and whose target no longer exists. It runs at the top of core config (every install) and in the hygiene phase of `dot self update`.

**Tombstones (`apply_tombstones`):** path-only **desired absences** for residue that is not a dangling stow link (script installs under `~/.local/share`, XDG cache/state, home files like `.blerc`). Declared in repo-root `tombstones.yaml`; applied idempotently by `apply_tombstones` in `engine/install.py` on every `dot self update` and during core config. Not a migration ledger — re-check forever, no-op when clean. Does not uninstall OS packages. Full schema and when-to-use: [tombstones.md](tombstones.md).

## Omarchy compatibility

On [Omarchy](https://omarchy.org/) (Arch Linux + Hyprland):

- Omarchy owns `~/.bashrc` and sources its defaults (starship, mise, zoxide, eza, etc.)
- Dotfiles layer on top via `.commonrc` — never replace Omarchy's shell setup
- Omarchy owns `~/.config/hypr` and `~/.config/omarchy` as **real directories**. Package defaults live in `/usr/share/omarchy/default/`; stock user templates in `/usr/share/omarchy/config/`. This repo copies only personal overlays (`hypr/overlays/*.lua`, monitor scripts, custom themes, branding) into those directories. Shell settings in `~/.config/omarchy/shell.json` are not copied: `omarchy/shell.overlay.json` is merged into the file key by key, because Omarchy treats `shell.json` as authoritative and does not merge its defaults back in. Plugin entries are matched by `id` and only updated if the plugin is already enabled. `omarchy refresh hyprland` restores stock templates without touching git; `dot self update` and `~/.config/omarchy/hooks/post-update.d/reapply-desktop-overlays` put overlays back.
- Do not commit a file just because an Omarchy update created it under `~/.config/hypr` or `~/.config/omarchy`. Diff against `/usr/share/omarchy/config/` to see whether it is stock.
- Active theme files live in `~/.local/state/omarchy/current/` (generated). They are not tracked.
- Dotfiles own `~/.config/starship.toml` (stowed from `starship/.config/starship.toml`); seeded byte-for-byte from Omarchy's default and evolved from there. `.commonrc` initializes starship on bash with a `$STARSHIP_SHELL` guard to avoid double-init on Omarchy.
- 1Password SSH agent path: `/opt/1Password/op-ssh-sign` (Linux) vs `/Applications/1Password.app/Contents/MacOS/op-ssh-sign` (macOS)
- 1Password SSH socket: `~/.1password/agent.sock` (Linux) vs `~/Library/Group Containers/2BUA8C4S2C.com.1password/t/agent.sock` (macOS)

## Production checkout and worktrees

`~/.dotfiles` is production: the checkout every symlink, shell and harness reads. Nothing is edited or committed there. Changes are made in a worktree or plain clone in the projects folder, one branch per change, and go live when they land on `origin/main` and `dot self update` pulls them into `~/.dotfiles`. The tmux layout is a bare clone in the projects folder (`<project>/.git`, worktrees beside it). A desktop app that opens a normal clone gets the new folder in `<repo>.worktrees` next to that clone (`dot wt new --no-window`). Either way the work is in a second checkout, so a half-finished change cannot leak into the live config.

`install.sh` defaults `DOTFILES_DIR` to `~/.dotfiles` and stops when it is started from any other copy. `bin/dot` always acts on the checkout it lives in, so a worktree's `bin/dot` changes `$HOME` to point into that worktree: run it with a scratch `HOME`. `scripts/check.sh` works from any checkout.

Worktrees start without submodules. The private `agent-files` overlay is therefore still written in production, by `dot project` and `/onboard`.

## Git submodules

| Submodule | Path | Branch | Purpose |
|-----------|------|--------|---------|
| tpm | `.tmux/plugins/tpm` | default | Tmux plugin manager |
| ssh-config | `.ssh` | main | Shared SSH host entries |
| omarchy themes | `omarchy/.config/omarchy/themes/*` | default | Omarchy theme submodules |
| agent-files | `agent-files` | main | Per-project & per-env AGENTS.md overlays — lazy-init via `dot project` (see [dot-agent.md](dot-agent.md)) |

`.ssh` and tpm are initialized by `machine.git_submodules` (the `git-submodules` core extra; a profile without `ssh-config` skips `.ssh`). Files deleted from `.ssh`'s working tree are checked out again; uncommitted edits there are reported and kept. Theme submodules are initialized by the `omarchy-themes` extra, `agent-files` lazily by `dot project` or `dot ai env`. Both the installer and `dot self update` set `push.recurseSubmodules=on-demand` in the repo-local git config, so pushing the parent pushes any referenced submodule commits first.

`dot self update` updates only initialized submodules (see [Network and 1Password](#network-and-1password)):

- **Branch-tracking (private) ones** — those with `branch =` in `.gitmodules` (`.ssh`, `agent-files`) — are fetched over SSH and fast-forwarded to `origin/<branch>` locally. A submodule with commits that are not on origin is left as is with a warning, and so is a parent gitlink that points at a commit origin does not have.
- **Pinned (public) ones** (tpm, initialized themes) update together in one background `git submodule update --remote --jobs 4`.

Submodule failures warn and never abort the update.

## SSH config

- `.ssh/` is a git submodule containing shared host entries (no OS-specific settings)
- `~/.ssh/config` is **not** a symlink — it's a generated file created by the `ssh-config` core extra that:
  1. Sets the correct `IdentityAgent` for the current OS (1Password socket path)
  2. `Include`s the shared submodule config
- Never put OS-specific paths (like `IdentityAgent`) in the submodule config

## Engine — `cli/`

Every installable item — tool binaries, stow configs, special handlers — is declared in `manifest.yaml`. Profiles in `profiles/*.yaml` curate which items run on which machine context. See [manifest.md](manifest.md) and [profiles.md](profiles.md) for full schema reference.

The engine is the Python package `dotcli` in `cli/src/dotcli/`, run through `bin/dot`. `bin/dot self check` validates the manifest, profiles, tombstones and `ai/models.yaml` against the schemas in `engine/model.py`.

| Module | Holds |
|---|---|
| `engine/model.py` | manifest, profile and tombstone schemas and loaders |
| `engine/host.py` | host facts (the `requires:` predicates) and package-manager detection (`arch`, `apt`, `brew`, `dnf`) |
| `engine/plan.py` | the install plan: package for this package manager, else release (script as fallback), else script |
| `engine/install.py` | `install_items`, `install_stow_config` (omadot, or a plain symlink without stow), `apply_tombstones` |
| `engine/release.py` | `install.release` downloads with checksums, `auto_update` upgrades ([manifest.md](manifest.md#installrelease)) |
| `engine/pkg.py` | batched package installs, `ensure_homebrew` / `ensure_stow` / `ensure_omadot` |
| `engine/gitops.py` | remote split, dotfiles pull, submodule init and update, theme submodules |
| `engine/machine.py` | core config, the core extras, profile picker and installers |
| `engine/update.py` | the `dot self update` phases |
| `engine/handlers.py` | handler registry: Python handlers, and bash functions in `scripts/handlers/*.sh` |
| `core/changes.py` | the change recorder and summary (phase timings; "No changes" when nothing changed) |
| `ai/` | harness installers, MCP writers, per-env agent files, `AI_TOOL` |

Bash handlers (`alacritty.sh`, `cargo.sh`, `desktop.sh`, `gitea.sh`, `neovim.sh`, `netbird.sh`, `ollama.sh`, `pods.sh`, `shell.sh`, `superwhisper.sh`, `windows.sh`) are referenced by name from `manifest.yaml`. Each call runs one function through `scripts/handler-run.sh <file> <function>`, which sources `scripts/handler-lib.sh` (`_info` / `_warn` / …, `note_change` into `$DOT_CHANGES_FILE`, `backup_item`, `link_file`, `ensure_link`, `is_dotfiles_link`, `op_ready`). They stay bash 3.2-safe. Install scripts in `scripts/tools/install-*.sh` are referenced via `install.script`, for tools a release download cannot cover.

## `dot self update`

`engine/update.py` runs these phases in order (`--dry-run` shows what would change and fetches nothing):

| Phase | What runs |
|---|---|
| `preflight` | stop on merge conflicts in the dotfiles repo (on a terminal, offer a hard reset to upstream) |
| `pull` | Split the dotfiles remote, then `git pull --rebase --autostash --no-recurse-submodules`. When the pull changed `cli/`, re-exec the new `bin/dot self update --resumed` to finish (shown as `restart`) |
| `submodules` | Split the remotes of the owner's public submodules, sync URLs that changed in `.gitmodules`, update the initialized submodules |
| `hygiene` | `link_dot_cli` (`bin/dot` → `~/.local/bin`, removes a retired `wto` link), `clean_stale_links` |
| `tombstones` | `apply_tombstones` |
| `reconcile` | `reconcile_profile`: `install_items` over the active profile's `items:` (add-only; skipped without a compatible active profile), then `sync_lumos_config` |
| `releases` | upgrade `install.release` items with `auto_update` |
| `ai` | `install_ai_<h>` for each enabled harness that reconcile did not already run |
| `env` | refresh the linked env's agent files, then the `AI_TOOL` default |
| `completion` | regenerate the cached `dot` tab completion |

Only the preflight and a failed dotfiles pull abort the update; any other failed phase is reported and the rest still run. It ends with a summary: each change it made on disk and the seconds per phase. A second run in a row prints "No changes". OS package upgrades are not part of `dot self update`; they are the `pkgup` shell function.

### Network and 1Password

- **HTTPS fetch, SSH push.** `gitops.split_remote` gives a GitHub `origin` an HTTPS fetch URL and, when no `pushurl` is set, the SSH form as `pushurl`. It applies to the dotfiles repo and to the initialized submodules of the same GitHub owner that track no branch; `.gitmodules` lists theme URLs over HTTPS. A dotfiles pull that fails on authentication over HTTPS is retried once over the SSH push URL.
- **Private submodules** (`.ssh`, `agent-files`) share one SSH connection: the first fetch opens a `ControlMaster` in a temp dir scoped to the run (one SSH agent approval), the rest reuse it in the background. With no SSH agent socket and no `~/.ssh/id_*` key they are skipped with a warning.
- **Public submodules** update in parallel with those fetches.
- **1Password** is needed only for the private submodules (SSH agent), MCP secret injection (only when the MCP inputs changed, see [Shared MCP configuration](#shared-mcp-configuration)), and the `gt` login (only when it is missing). Secrets are read per ref and substituted literally into the parsed JSON, so `&`, `\` and `"` survive.

## System detection

- Host facts and the package manager: `engine/host.py` (Omarchy: `/usr/share/omarchy` or `~/.local/share/omarchy` exists); shell code uses `$OSTYPE`
- macOS: Homebrew for packages (auto-installed by the installer if missing)
- Arch Linux: pacman/yay for packages
- Debian/Ubuntu: apt, with `install.release` downloads or scripts for tools apt lacks (`bat` and `fd` come from their releases, since apt ships them as `batcat` / `fdfind`)
- Amazon Linux 2023: dnf; no stow, so stow packages are linked directly

## AI config (`ai/`)

Shared AI agent configuration owned by this dotfiles repo at `~/.dotfiles/ai/`. Grok Build, OpenCode, Claude Code, Antigravity CLI, and Topsoil are peer harnesses: each has its own installer that links or generates straight from `ai/` into its own tree, and none reads another harness's files. For directory layout and how to add skills/agents/rules, see [ai.md](ai.md).

The code is `cli/src/dotcli/ai/`. Everything renders into a `Target` (checkout, home, profile, harnesses), so the same code configures this machine or a scratch home.

**Which harnesses are configured:** `ai/harness.py` holds the registry (`claude`, `grok`, `opencode`, `antigravity`, `topsoil`, their config dirs and instruction files). A harness is enabled when the active profile lists it in `items:`, or, with no active profile, when it is installed. Every installer and MCP writer returns early for a harness that is not enabled. With an active profile, `dot self install`, `install_items`, and the manual picker refuse a harness the profile doesn't list (`harness.allowed`).

**What `install_ai_grok` does** (`ai/grok.py`, `ai/grok_toml.py`):
- Symlinks `ai/skills/*`, `ai/agents/*`, and `ai/hooks/*` into `~/.grok/{skills,agents,hooks}/` (`ai/hooks/dotfiles.json` registers the hooks)
- Flattens `ai/rules/**/*.md` into `~/.grok/rules/<basename>.md`
- Seeds `~/.grok/config.toml` from `grok/.grok/config.toml` only if missing; never overwrites the live file
- Forces `[compat.claude]` off (the Claude installer fills `~/.claude`, so Grok would load everything twice) and `[folder_trust] enabled = false`; merges trusted folders
- Always upserts `grok/.grok/base.toml` into the live file
- If `grok/.grok/overlays/<active-profile>.toml` exists, upserts it after the base (e.g. work Bedrock). Overlays hold Grok-only settings; MCP tables in an overlay are ignored with a warning. Profile wins on conflict; `model.*` overlay tables replace wholesale.
- Symlinks `pager.toml` and `keybindings.toml`
- When `~/.cursor` exists (the Grok Build desktop app, which runs Cursor's agent host), also syncs `~/.cursor/skills/`, renders `~/.cursor/agents/` (unquoted `model:`, `readonly: true` for read-only agents, foreign keys dropped), renders `alwaysApply: true` `.mdc` rules into `~/.cursor/rules/`, merges `sessionStart` / `preToolUse` / `stop` hooks into `~/.cursor/hooks.json`, and syncs any linked `dot ai env` into `~/.cursor/rules/dot-ai-env.mdc` and `~/.cursor/skills/`

**What `install_ai_opencode` does** (`ai/opencode.py`; skips until `~/.config/opencode` is stowed; never creates it):
- Links each `ai/skills/<name>` into `~/.config/opencode/skills/` (a real dir inside the stowed, gitignored package dir). OpenCode also reads `~/.claude/skills`; duplicates resolve by precedence to the same files.
- Builds `opencode.json` from `opencode.json.tpl` (providers, plugins), agents (from `ai/agents/*.md`) and `instructions` (paths of `ai/rules/**/*.md`), keeping the live file's own keys such as `mcp`. The file is written only when it changes, mode 600 from the start (it holds MCP secrets).
- Reloads the background OpenCode service only when `opencode.json` changed, at most once per run (the MCP writer shares the same reload)

**What `install_ai_claude` does** (`ai/claude.py`):
- Symlinks `ai/skills/*` into `~/.claude/skills/` (skipping Claude's reserved `skills/synced`) and `ai/agents/*` into `~/.claude/agents/`; flattens rules into `~/.claude/rules/`
- `claude.ensure_settings` merges the Stop / Notification (permission and elicitation prompts only) / UserPromptSubmit command hooks into `~/.claude/settings.json`
- Sets `attribution` to `{commit: "", pr: "", sessionUrl: false}` in the same file so Claude never adds `Co-Authored-By` trailers, PR bylines, or session links

**What `install_ai_antigravity` does** (`ai/antigravity.py`):
- Symlinks `ai/skills/*` into `~/.gemini/config/skills/` (leaving Omarchy's own links alone) and installs `ai/agents/*.md` into `~/.gemini/config/agents/` (dropping Claude-shaped `tools:` / `hooks:` and `effort:`)
- Renders `ai/rules/**/*.md` into `~/.gemini/config/rules/<basename>.md` with `trigger: always_on` frontmatter
- `antigravity.ensure_hooks` owns the `dotfiles` entry in `~/.gemini/config/hooks.json`

**What `install_ai_topsoil` does** (`ai/topsoil.py`):
- Mirrors `ai/skills/*` as real directories under `~/.topsoil/skills/` whose files are symlinks
- Writes `~/.topsoil/TOPSOIL.md` as `@~/…` includes of `ai/rules/**/*.md` plus `@~/.topsoil/AGENTS.md`
- Merges `ai/hooks` registrations and credential `Read` denies into `~/.topsoil/settings.json`
- Blanks commit and PR attribution in `~/.topsoil/config.json` without touching region, profile or model
- Leaves `ai/agents/` alone: Topsoil does not load user-level agents yet

**Hooks:** scripts live once in `ai/hooks/`; registration is per harness (Grok via `ai/hooks/dotfiles.json`, Claude via the `settings.json` merge above, Antigravity via `antigravity.ensure_hooks`, Topsoil via the `settings.json` merge in `ai/topsoil.py`, OpenCode via the `opencode/.config/opencode/plugins/notify-sound/tui.js` plugin that calls `stop_notify.sh`). Grok's and Antigravity's payloads are camelCase and Claude's and Topsoil's are snake_case, so shared scripts read the field names each harness sends. `pre_tool_use_boundaries.sh` joins `command` and `args` when a payload sends them apart.

**Per-env instructions:** `dot ai env link` links `agent-files/env/<name>/AGENTS.md` into each enabled harness's user instructions file. See [dot-agent.md](dot-agent.md).

**Shared MCP:** `generate_mcp_configs` (post_install on `grok`, `opencode`, `claude`, `antigravity`, and `topsoil`, or `dot ai mcp`) — see [Shared MCP configuration](#shared-mcp-configuration).

**`dot self update`:** after `reconcile_profile`, runs `install_ai_<h>` for each enabled harness the reconcile did not already install, then `env.refresh` (re-links the current env's targets and skills, drops legacy hops) and `tool.apply_default`.

**Default harness:** profile `ai.default` picks the harness for `tav`/`wtc`/`wta`. The `ai-tool` core extra and `dot self update` write `AI_TOOL` / `AI_TOOL_RESUME` into `~/.localrc` from it only when `~/.localrc` has no `AI_TOOL`. `dot ai tool [TOOL]` overrides; its picker lists only enabled harnesses. A project can set its own with `dot project harness`; that wins over `AI_TOOL` unless the worktree already saved a harness.

**Idempotency:** skill, agent and rule links that already point at the right `ai/` entry are kept, so running sessions never see one vanish; only missing or wrong links are made. `links.clean_ai_symlinks` then removes the other links in the target directory that point into `~/.dotfiles/ai/` (or legacy `ecc/`). Agents with a `job:` are rendered files, rewritten only when their content changes and kept as they are when `ai/models.yaml` cannot be resolved.

**1Password:** `core/op.py` resolves `op://` secret references across multiple 1Password accounts by building a vault-to-account map and reading per account (standard `op inject` only supports one account per call). A service account token, when present, is used instead.

## Methodologies

### Symlink strategy: merge vs replace

Use `link_file` (symlinks the entire directory) when the directory is exclusively owned by one source. Use per-item links when personal files need to coexist alongside sourced files: `links.link_entries` in `dotcli/ai/links.py` links each `ai/` skill, agent, and hook into a harness's own dir, so personal and env skills sit next to them.

### Dynamic config merging

When two sources contribute to a single config file (e.g., generated AI agents + personal config in `opencode.json`), merge at install time (a deep merge, as `opencode.deep_merge` does) rather than maintaining a combined copy. The base config comes first, personal overrides second (wins on conflicts). This eliminates duplication and keeps each source independently maintainable.

### Shared MCP configuration

MCP servers are defined once in `~/.dotfiles/ai/mcp-servers.json.tpl` (`command`/`args`/`env`/`url` JSON with `op://` secret references; `"default": true` on context7 and firecrawl). When a `dot ai env` env is linked, `agent-files/env/<name>/mcp.json` is deep-merged onto that roster first (`env` and `headers` key by key; unknown server names are dropped). That file is how a machine adds hosts and credential commands without putting them in this repo. The active profile's `mcp:` block is the only source of truth for which servers run: `mcp.enable` picks them (the roster's `default: true` servers when there is no profile or no block) and `mcp.override.<server>` patches launch fields. Overrides apply after the env merge; then `$HOME` is expanded in the template, before 1Password injection, so a secret's own text is never edited. Only enabled servers are resolved, so unused servers' secrets are never fetched or written. The regen hash includes the env overlay, so editing it retriggers a write.

`generate_mcp_configs` writes exactly the enabled set to every enabled harness:
- **Grok Build CLI** (`write_grok`): `[mcp_servers.*]` spliced into live `~/.grok/config.toml` by `grok_toml.merge_config` (atomic replace; the rest of the file stays byte-for-byte), which also removes those names from `[tools] disabled_mcp_servers`
- **OpenCode** (`write_opencode`): `mcp.servers` in `~/.config/opencode/opencode.json`
- **Claude Code** (`write_claude`): `mcpServers` in `~/.claude.json`; roster names not enabled are removed, hand-added non-roster servers stay
- **Antigravity CLI** (`write_antigravity`): `mcpServers` in `~/.gemini/config/mcp_config.json`; same merge as Claude, with `url` / `headers` for remote servers
- **Topsoil** (`write_topsoil`): `mcpServers` in `~/.topsoil/mcp.json`; Claude's stdio/http/sse shape, same merge as Claude
- **Grok Build desktop app** (`_write_grok_desktop`, run by `write_grok`; not the Grok Build CLI above): `mcpServers` in `~/.cursor/mcp.json`, the same merge and shape as Antigravity. The desktop app runs Cursor's agent host, which does not read `~/.grok/config.toml`. Skipped when `~/.cursor` does not exist; recorded in `~/.cache/dotfiles/grok-desktop-mcp-servers`

Each writer replaces its file only when the result differs. Hand toggles inside a harness are reset by the next regen. The run, and with it every 1Password call, is skipped when `~/.cache/dotfiles/mcp-servers.hash` (roster + profile `mcp:` block + harness list) is unchanged and each harness still has the names recorded in `~/.cache/dotfiles/<harness>-mcp-servers`. The hash is saved only when every harness took the write, so a failed one is retried next run. `dot ai mcp` forces a run.

### Gitignore for generated symlinks in stowed dirs

When creating symlinks inside a stowed directory (e.g., `~/.config/opencode/commands/`), those symlinks resolve through the stow symlink into the dotfiles git tree and show as unstaged changes. Add them to the package's `.gitignore` to prevent this.

## Tool-specific notes

- **Kubernetes:** configs in `~/.kube/`, use `kcs` (select config), `kca` (load all)
- **fzf:** many functions (`kcs`, `kn`, `kc`, `kl`, `ke`, etc.) use fzf when no args provided
- **1Password:** `opl` function for CLI login, SSH agent for git signing
