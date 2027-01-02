# Dotfiles

Personal dotfiles for macOS, Linux (including [Omarchy](https://omarchy.org/) and a headless Amazon Linux 2023 server), and WSL2. Shell configs, dev tools, and app configs managed across machines.

## Install

Clone over HTTPS. On a fresh machine the 1Password SSH agent isn't set up yet, so an SSH clone would fail, and there is no need to switch later: `dot self update` keeps fetching over HTTPS and sets an SSH push URL, so only pushes need the SSH key.

```bash
git clone https://github.com/christian-deleon/dotfiles.git ~/.dotfiles
cd ~/.dotfiles
./install.sh          # sets up uv and the dot CLI, then core config and pickers
```

For provisioning tools with no terminal, `./install.sh --profile <name>` installs that profile without the picker. It is safe to run again; see [docs/profiles.md](docs/profiles.md#unattended-install).

`install.sh` needs only git and curl: it installs [uv](https://docs.astral.sh/uv/), links `~/.local/bin/dot` to `bin/dot` (the Python CLI in `cli/`), and hands over to `dot self install`. Only the bare minimum runs unconditionally — shell config and the `dot` CLI. Then you pick:

- **A profile** — a curated, hand-authored set of tools + configs for a specific machine context (`omarchy-personal`, `wsl-personal`, `wsl-work`, `macos-personal`, `dev-server`, …). Only profiles whose `requires:` predicates pass on the host appear in the picker.
- **Manual selection** — ad-hoc picker of core extras + individual items from `manifest.yaml`. Use this on a brand-new machine type, then author a profile when you're ready to reproduce it elsewhere.

On `dot self update`, the active profile is reconciled (missing items get installed; profile reconcile is add-only). Residue from *retired* tools is cleaned via [`tombstones.yaml`](tombstones.yaml) — see [docs/tombstones.md](docs/tombstones.md).

If `op` (1Password CLI) is missing, MCP servers that need secrets are skipped automatically; the keyless ones still install.

On a headless host without the 1Password app, put a service account token in `~/.config/op/service-account-token` (mode 600, directory 700). Your shells export it as `OP_SERVICE_ACCOUNT_TOKEN`, so `op`, `dot` and the installer all sign in with it. Service accounts cannot read Personal or Private vaults, so the items they need must live in a shared vault.

## `dot` CLI

```bash
dot self edit                  # Open dotfiles in $EDITOR
dot self update [--dry-run]    # Pull, update submodules, clean up, reconcile profile, refresh AI
dot self install               # Interactive: pick a profile or items manually
dot self install <name>...     # Install one or more items directly (binary + config for bundles)
dot self install --dry-run     # Show the install plan for the active profile (or given items)
dot self profile list          # Show profiles with compatibility / active markers
dot self profile show          # Print the currently active profile
dot self profile use <name>    # Switch active profile and run reconciliation
dot self doctor                # Read-only report: uv, dot link, profile, 1Password, sandbox policy
dot self aliases [query]       # Browse aliases and functions with fzf; Enter copies the name
dot ai tool [TOOL]             # Pick the AI CLI that tav, wtc and wta launch
dot project harness [TOOL]     # Set this project's harness; the machine default stays
dot ai mcp                     # Rewrite every enabled AI harness's MCP servers from the profile
dot ai env link <name>         # Symlink per-environment AGENTS.md into each AI harness
dot ai env unlink|list|status
dot project show               # This project's root, default branch, private home and profile
dot project where              # Bare project or plain clone, which folder, branch, tmux or not
dot project link [name]        # Symlink per-project AGENTS.md (private overlay submodule)
dot project unlink             # Remove the per-project symlinks
dot project list|status|pull   # List projects / show cwd state / pull latest agent-files
dot recall                     # Search issues, conversations and commits as you type, filter with fzf
dot recall search "<question>"  # Search issues, conversations and commits by words and meaning (docs/recall.md)
dot recall issue <n>           # Brief a ticket: links, what was filed later, similar work
dot recall similar             # Existing code closest to what this branch adds
dot sb up|agent|sh|…           # Run this project's agents in a sandbox (docs/sandbox.md)
dot theme add <url>            # Add an Omarchy theme submodule
dot theme list                 # List installed Omarchy themes
dot theme update               # Pull latest from all theme submodules
dot brew bundle <profile>      # macOS: install Homebrew packages (home/work)
dot brew save <profile>        # macOS: save current Homebrew packages
```

In an interactive shell, `dot self update` also reloads your aliases, functions and completions, so new ones work without opening a new terminal. Changes to the environment, prompt or history settings still need a new shell.

### Agent files (`dot project`, `dot ai env`)

Two scopes of overlay agent files, sourced from the private `agent-files` submodule (synced across machines via private GitHub). What `dot` writes there is committed and pushed, and the new submodule pointer goes straight to the dotfiles `origin/main`. Edits you make yourself are yours to commit.

**Per-project — `dot project link`.** For projects where `AGENTS.md` can't be committed and `.gitignore` can't be modified. Content lives in `agent-files/projects/<project>/AGENTS.md`; the project gets a symlink excluded via the shared `.git/info/exclude`. An untracked leftover `CLAUDE.md` is migrated to `AGENTS.md`. `wtc` links every new session folder automatically.

**Per-environment — `dot ai env link <name>`.** For machine- or environment-scoped context. Content lives in `agent-files/env/<env>/AGENTS.md` and is symlinked into the user instructions file of each AI harness on the machine (`~/.claude/CLAUDE.md`, `~/.grok/AGENTS.md`, `~/.config/opencode/AGENTS.md`, `~/.gemini/config/AGENTS.md`). Machine-only skills in `agent-files/env/<env>/skills/` link into each harness's skills dir. The symlinks themselves are the state. Opt out with `dot ai env unlink`.

## Lumos

Interactive Bash 5+ shells load [Lumos](https://github.com/christian-deleon/lumos), a native Rust Readline plugin (`enable -f ~/.local/bin/lumos.so` or `~/.local/lib/lumos/lumos.so`) loaded at the end of `.commonrc` and auto-updated from GitHub Releases during `dot self update`. Everything runs in-process with zero external dependencies and sub-0.05 ms redraws while keeping stock Readline, Starship, and Bash completions intact. On a machine that should skip it, `dot self lumos disable` keeps the plugin installed and stops new shells for the active profile from loading it; `dot self lumos enable` turns it back on.

- **Ghost & inline fuzzy suggestions** — frecency-ranked ghost autosuggestions across history, commands, subcommands, and paths. When no exact prefix matches, inline fuzzy matching (`kugesec` or `ku g sec` → `→ kubectl get secrets`) searches history, built-in CLI catalogs, and cached `--help` trees.
- **Native inline fuzzy pickers** — `Ctrl+R` opens a pure-Rust inline drawer below the prompt (pre-filled from the current line, syntax-highlighted, with repo/directory scoping, sort toggles, catalog mode, and atomic history deletion); `Tab` opens a native completion picker when multiple candidates match; `Shift+Tab` fuzzy-searches multi-level `--help` subcommand trees with live streaming discovery.
- **Live syntax highlighting & Omarchy theme sync** — valid vs. unknown commands, flags, strings, operators, variables, `LS_COLORS` paths, and matching brackets; automatically follows Omarchy's active dark/light `colors.toml` live across open terminals.
- **Line-editing ergonomics** — prefix-filtered `↑`/`↓` history navigation, `Alt+S` `sudo` toggle, alias/dot-path (`...`)/abbreviation (`L`, `J`, `Y`, `G`) expansion with dim previews, alias reminders, and fast native `HISTFILE` deduplication on startup.

| Keybinding | Action |
|---|---|
| `→` / `End` / `Ctrl+F` | Accept full ghost suggestion or inline fuzzy replacement |
| `Alt+→` / `Ctrl+→` / `Alt+F` | Accept next word of ghost suggestion |
| `Alt+N` / `Alt+P` | Cycle next / previous inline fuzzy match |
| `Ctrl+R` | Native history & catalog picker (`Ctrl+S` sort, `Ctrl+D` repo/dir scope, `Ctrl+T` catalog, `Ctrl+X`/`Alt+D` delete) |
| `Tab` | Completion (native inline fuzzy picker on multiple matches) |
| `Shift+Tab` | Native multi-level subcommand-tree fuzzy finder |
| `↑` / `↓` | Prefix-filtered history search |
| `Alt+S` | Toggle `sudo ` without losing cursor position |
| `Alt+E` / `Enter` | Expand aliases, dot-paths, and abbreviations (in place / before running) |

Configuration is stowed from [`lumos/.config/lumos/config.toml`](lumos/.config/lumos/config.toml) to `~/.config/lumos/config.toml` and reloads automatically on save (or via `lumos reload`). Inspect active settings with `lumos status` and diagnostics with `lumos doctor`.

## Windows bootstrap

For a fresh Windows machine. `windows/bootstrap.ps1` installs Alacritty and JetBrainsMono Nerd Font (winget, or Scoop on accounts without admin rights), drops a Windows-side Alacritty config (`%APPDATA%\alacritty\alacritty.toml`) that auto-launches WSL Ubuntu-26.04 when Alacritty starts, then installs WSL Ubuntu-26.04.

From PowerShell — no admin needed; UAC will prompt if individual steps require it:

```powershell
irm https://raw.githubusercontent.com/christian-deleon/dotfiles/refs/heads/main/windows/bootstrap.ps1 | iex
```

On a brand-new Windows machine where WSL features have to be enabled, the WSL step may need a reboot first. If the script warns about that, **reboot Windows and re-run the same one-liner** — it's safe to run twice (winget steps are idempotent, and `wsl --install` resumes correctly after the reboot).

After Ubuntu-26.04 is installed, launch the Ubuntu app from the Start menu, finish the first-time user setup, then inside Ubuntu:

```bash
git clone https://github.com/christian-deleon/dotfiles.git ~/.dotfiles
cd ~/.dotfiles && ./install.sh
```

## Working on this repo

`~/.dotfiles` is the production copy that everything links to, so nothing is edited there. Changes are made in `dot wt` worktrees of a second clone in your projects folder, one branch each, and go live when they land on `main` and `dot self update` pulls them in. `install.sh` refuses to run from a worktree, and a worktree's `bin/dot` acts on that worktree (try it with a scratch `HOME`); `bash scripts/check.sh` runs anywhere. Details in [docs/architecture.md](docs/architecture.md#production-checkout-and-worktrees).

## App Configs

App configs (`~/.config/`) are mostly managed via [GNU Stow](https://www.gnu.org/software/stow/) + [omadot](https://github.com/tomhayes/omadot). Stow packages must be **declared in `manifest.yaml`** (`config.type: stow`) — the installer does not auto-discover them from the filesystem. Profiles (or `dot self install <name>`) select which items to install.

`hypr` and `omarchy` are the exception: Omarchy owns `~/.config/hypr` and `~/.config/omarchy`. This repo only copies personal overlays in (see [docs/architecture.md](docs/architecture.md)). Do not `omadot put hypr` or `omadot put omarchy`.

**New config from scratch** — in a worktree, write the files, add a manifest entry and commit; stow once it lands:

```bash
mkdir -p <package>/.config/<package>/
# ...edit files in <package>/.config/<package>/...
# add <package> to manifest.yaml with config.type: stow (and to profiles as needed)
git add <package> manifest.yaml profiles/ && git commit
# after it lands on main and `dot self update` pulls it:
omadot put <package>     # creates symlink ~/.config/<package> -> ~/.dotfiles/<package>/.config/<package>
```

**Importing an existing `~/.config/<package>/`** into the repo:

```bash
mkdir -p <package>/.config && cp -r ~/.config/<package> <package>/.config/   # in a worktree
# add manifest + profile entries if this is a new item
git add <package> manifest.yaml profiles/ && git commit
# after it lands on main and `dot self update` pulls it:
omadot put <package>     # replace original with symlink to dotfiles
```

Stale `~/.config/<pkg>` symlinks from packages that have since been dropped are cleaned automatically on every `./install.sh` and `dot self update`. Non-stow residue (script installs, XDG data/cache, home files) is declared in `tombstones.yaml` and removed by the same entry points.

## AI Config

Skills, agents, rules, hooks, and the MCP roster live once in `ai/` and feed five peer AI harnesses: **Claude Code**, **Grok Build**, **OpenCode**, **Antigravity CLI**, and **Topsoil**. Each machine's profile lists the harnesses it gets (`omarchy-personal` has all five; the other personal profiles have the original four; the work profile has Grok, OpenCode and Topsoil), which MCP servers are on, and the default harness that `tav`, `wtc` and `wta` launch.

- **Claude Code** — skills, agents, and flattened rules symlink into `~/.claude/`; notify, session-state, and issue close-out hooks merge into `settings.json`; MCP servers merge into `~/.claude.json`. Aliases: `cl`, `cca`.
- **Grok Build** — skills, agents, hooks, and flattened rules symlink into `~/.grok/`; `config.toml` seeded if missing, with `grok/.grok/base.toml` and an optional per-profile overlay merged in; MCP written as `[mcp_servers.*]`. Aliases: `gr`, `gra`. `Alt+M` opens the model picker from the prompt; inside tmux, `Alt+E` opens the effort menu. When the Grok Build desktop app is present (`~/.cursor`), it also gets skills, rendered subagents (`readonly: true`, unquoted models), `alwaysApply: true` `.mdc` rules, `hooks.json`, and `mcp.json` there.
- **OpenCode** — skills symlink into `~/.config/opencode/skills/`; agents, rules, and MCP are generated into `opencode.json`. Personal Bedrock ARNs use `{env:BEDROCK_AWS_ACCOUNT_ID}`; work GovCloud uses `WORK_BEDROCK_API_KEY` (not the personal `/connect` key). Aliases: `oc`, `oca`.
- **Antigravity CLI** (`agy`) — installed to `~/.local/bin` without touching shell rc files; skills and agents land in `~/.gemini/config/`, rules are written there with an `always_on` trigger, hooks merge into `hooks.json`, MCP into `mcp_config.json`. Aliases: `ag`, `aga`.
- **Topsoil** — installed to `~/.local/bin` from a GitHub release; skills are real directories of file links under `~/.topsoil/skills/`, rules and the env `AGENTS.md` are included from `TOPSOIL.md`, hooks merge into `settings.json`, MCP into `mcp.json`. Aliases: `to`, `toa`.
- **Models per job** — `ai/models.yaml` picks each harness's model and effort for planning, implementing, reviewing, small changes, and monitoring. The planner, implementer, reviewer and monitor subagents and `wtc` sessions use it; a profile can override it for one machine.
- **MCP servers** — defined once in `ai/mcp-servers.json.tpl`, switched on per machine by the profile's `mcp:` block. A linked env may add `agent-files/env/<name>/mcp.json` for hosts and credential commands that stay out of this repo. 1Password secrets are injected only for enabled servers. `dot ai mcp` rewrites every harness.

`dot self update` re-links every harness on the profile. See [docs/ai.md](docs/ai.md).

**Coordinating worktree sessions.** `wtc` starts an agent session in a new worktree folder with a generated name, on the latest default branch; the session names its branch once the work is clear, and the tmux window shows that branch. `dot wt ls` lists every worktree with its git state, whether its agent is working, idle or blocked, and the model it runs; `dot agent claim` hands out shared resources. Sessions finish with `/closeout`; `/onboard` records a project's own rules. See [docs/ai.md](docs/ai.md#worktree-sessions).

## Manifest and Profiles

Every item the repo knows about — tools, configs, bundles, handlers — is declared in `manifest.yaml`. Profiles in `profiles/*.yaml` curate which items run on which machine context. See [docs/manifest.md](docs/manifest.md) and [docs/profiles.md](docs/profiles.md).

## Docs

- [Architecture](docs/architecture.md) — installer flow, stow, SSH, AI plumbing
- [Common operations](docs/common-operations.md) — add aliases, functions, manifest items, configs
- [Manifest schema](docs/manifest.md) — the universal inventory of items
- [Profiles](docs/profiles.md) — curated per-machine install sets
- [Tombstones](docs/tombstones.md) — desired-state absences for retired tools
- [Recall](docs/recall.md) — searching a project's history by words and meaning
- [AI config](docs/ai.md) — skills, agents, rules, MCP for Claude Code, Grok, OpenCode, Antigravity, and Topsoil
- [Agent-file overlays](docs/dot-agent.md) — per-project and per-env AGENTS.md via `dot project` and `dot ai env`
- [Functions reference](docs/functions.md)
- [Aliases reference](docs/aliases.md)
- [Shell style](docs/shell-style.md) — bash conventions for this repo
- [Windows bootstrap](docs/windows-bootstrap.md) — `windows/bootstrap.ps1`

## License

This project is open source and available under the [MIT License](LICENSE).
