# Common Operations

Step-by-step walkthroughs for the most common modifications to this repo. Load this when you're about to add or change something.

## Adding new aliases

1. Add to `.aliases` file, group with related (Kubernetes, Git, Docker)
2. Use consistent prefixing (e.g., `k*` for kubectl, `f*` for flux)
3. Check for conflicts with functions in `.functions` (e.g., don't alias `sk` if `sk()` function exists)
4. Update `docs/aliases.md`
5. Update `README.md` if significant

## Adding new functions

Functions live in topic fragments under `functions.d/`. The `.functions` file is just a loader that sources every `*.sh` in that directory.

1. Pick the right fragment (`functions.d/kubernetes.sh`, `git.sh`, `aws.sh`, etc.) and add the function with a one-line `#` description above it. If the topic doesn't fit any existing fragment, create a new `functions.d/<topic>.sh` starting with `# Category: <Name>` — no other wiring is needed.
2. Consider fzf integration for interactive selection.
3. Run `bash scripts/check-descriptions.sh` — description must be single-line, ≤60 chars.
4. Update `docs/functions.md` with examples.
5. `dot self aliases` auto-parses every fragment in `functions.d/`.
6. Update `README.md` for major utilities.

## Adding a tab completion

Completions live in topic fragments under `completions.d/` (mirroring `functions.d/`). A loop in `.commonrc` sources every `*.sh` for both bash and zsh — no symlink or manifest entry needed. They are written **once** in bash style and shared with zsh via `bashcompinit`.

1. Pick the right fragment (`completions.d/kubernetes.sh`, `aws.sh`, etc.) or create a new `completions.d/<topic>.sh` starting with `# Category: <Name>`.
2. Add a `_comp_<name>()` function and register it with `complete -F _comp_<name> <cmd> [<cmd>...]`. Tag the function with a `# internal:` comment (≤60 chars) so `check-descriptions.sh` skips it. Reuse the shared helpers in `completions.d/00-helpers.sh` (`_comp_reply`, `_comp_kctx`, `_comp_kns`, `_comp_aws_profiles`, …).
3. **Stay in the portable subset** (see the header in `00-helpers.sh`): only `COMP_WORDS` / `COMP_CWORD` / `compgen -W` / `complete -F`. No `compopt`, no `complete -o default`, no `_init_completion` — they break under zsh's bashcompinit.
4. Bound any remote source (`--request-timeout=2s`) and redirect `2>/dev/null` so a dead cluster degrades to an empty (silent) completion.
5. Aliases (not functions) only complete under bash; zsh covers them via alias expansion + the tool's native completion. Don't `setopt complete_aliases`.
6. Verify: `bash -n completions.d/<file>.sh`, `bash scripts/check-descriptions.sh`, then test in a fresh shell (or simulate by setting `COMP_WORDS`/`COMP_CWORD` and calling the `_comp_*` function).
7. Update the Tab completion table in `docs/functions.md`.

## Adding a new manifest item

Full walkthrough in [manifest.md](manifest.md). Short version:

1. Add an entry to `manifest.yaml` with `description`, optional `install:` block, optional `config:` block, optional `requires:` predicates.
2. For `config.type: stow`: create the stow package at `<item>/.config/<item>/`. For `config.type: handler`: add the function to the appropriate file in `scripts/handlers/` (or a Python handler to `PYTHON_HANDLERS` in `cli/src/dotcli/engine/handlers.py`).
3. For hosts with no package, prefer an `install.release` entry (GitHub-style release binary). Write `scripts/tools/install-<item>.sh` and reference it via `install.script` only for a custom installer. See [manifest.md](manifest.md#installrelease).
4. Test: `bin/dot self install --dry-run <item>` shows the plan; `bash scripts/check.sh` validates the manifest.
5. Update `README.md` tool list if appropriate.

## Retiring a tool or config (tombstones)

Profile reconcile is **add-only** — dropping an item from `profiles/*.yaml` does not delete it from machines. Stow packages also get dangling-symlink cleanup when the package dir leaves the repo. For anything else (script installs, XDG data/cache/state, home files):

1. Remove the package / manifest entry / profile items as usual.
2. Add a **tombstone** to `tombstones.yaml` listing residue paths (see [tombstones.md](tombstones.md)).
3. `bin/dot self check` passes; names are single path segments only.
4. On each machine, `dot self update` runs `apply_tombstones` and deletes those paths if present.

Example residue for a script-installed tool named `foo`:

```yaml
foo:
  description: Retired foo CLI script install
  xdg_config: [foo]
  xdg_data: [foo]
  xdg_state: [foo]
  xdg_cache: [foo]
```

## Adding a new app config to omadot

> **STOP — read this before touching `~/.config/` directly.**
> Most configs are managed via omadot. Create files in the dotfiles repo first, then stow.
> **Hyprland / Omarchy:** do not stow `~/.config/hypr` or `~/.config/omarchy`. Edit `hypr/overlays/` or `hypr/scripts/` (or `omarchy/` themes/branding) and run `dot self install hypr` / `dot self install omarchy` (or `dot self update`) so the handler copies them in.

## Hypr / Omarchy overlays

Personal desktop files (not the Omarchy package):

- Binds, monitors, input, looknfeel, autostart, scratchpad layout, work layout, global workspaces 1–10 (`classic-workspaces.lua` undoes Omarchy 4.5's per-monitor workspaces) → `hypr/overlays/<file>.lua`
- Desktop helper scripts → `hypr/scripts/` (`monitor-setup.sh`, `monitor-listener.sh`, `screen-rescue.sh`, `square-tile-toggle.sh`, `screenshot-to-dev.sh` (Shift+Print: region screenshot onto the dev server, remote path copied for pasting into Claude Code over SSH) are installed; `lid-handler.sh` / `lock-session.sh` are kept in-repo only)
- Custom themes → `omarchy/.config/omarchy/themes/<name>/` (git submodules)
- Branding → `omarchy/.config/omarchy/branding/`
- Menu overrides → `omarchy/.config/omarchy/extensions/omarchy-menu.jsonc`

Do not commit stock templates, hook samples, `current/`, or `*omarchy-upgrade*` backups. Those belong to Omarchy.

**For a brand-new tool config (most common case):**

1. **Create files in your worktree:**
   ```bash
   mkdir -p <pkg>/.config/<pkg>/
   # Write config files there, e.g.:
   # <pkg>/.config/<pkg>/config.toml
   ```
2. **Add a manifest entry** with `config.type: stow` (and `description:` plus any `requires:` predicates). See [manifest.md](manifest.md).
3. **Add to profiles** that should include the new config (`profiles/<name>.yaml` → `items:` list).
4. **Commit:**
   ```bash
   git add <pkg>/ manifest.yaml profiles/
   git commit
   ```
5. **Stow it** once the change has landed and `dot self update` has pulled it into `~/.dotfiles` — creates the `~/.config/<pkg>` symlink:
   ```bash
   omadot put <pkg>
   ```

**To import an existing `~/.config/<pkg>/` into the dotfiles repo** (only if it already exists and isn't stowed):

1. Copy it into your worktree: `mkdir -p <pkg>/.config && cp -r ~/.config/<pkg> <pkg>/.config/`. Not `omadot get`: it writes into production `~/.dotfiles`, and those untracked files would block the `dot self update` pull once the same files land.
2. Follow steps 2–5 above

**Do NOT:**
- Write files directly to `~/.config/<pkg>/` — they won't be tracked by git
- Use `omadot get`: it writes into production `~/.dotfiles` (copy into your worktree instead)
- Use `omadot put --all`

## Modifying the `dot` CLI, `install.sh` and the bash handlers

The engine is the Python package in `cli/` (layout in [architecture.md](architecture.md#engine--cli)). `install.sh` is only the bootstrap and `dot.sh` only maps old command names to `bin/dot`; put new logic in `cli/src/dotcli/`, not in either.

1. **Python in `cli/`**: tests go test-first in `cli/tests/`; `bash scripts/check.sh` runs ruff, pyright and pytest. Commands are click groups in `cli/src/dotcli/commands/`.
2. **Changes and output**: record each change made on disk with `changes.RECORDER.note("<what>")` (bash handlers: `note_change "<what>"`) so the `dot self update` summary lists it. Print through `dotcli.core.ui` (bash: `_info`, `_success`, `_warn`, `_error` from `scripts/handler-lib.sh`).
3. **Prompts** only behind `ui.interactive()` (stdin and stdout are a terminal). `./install.sh --profile <name>` must complete with no terminal attached. Homebrew auto-installs on macOS.
4. **Core config**: `machine.core_config` always runs — link cleanup, tombstones, shell config, dot CLI. Don't add anything here that depends on external services or could fail on a restricted machine.
5. **Core extras**: one `CoreExtra` row in `engine/profiles.py` (name, preselect predicates, description) and its function in `EXTRAS` in `engine/machine.py`. Profiles list them via `core_extras:`; manual mode preselects the rows whose predicates pass.
6. **Items**: declared in `manifest.yaml` (see [manifest.md](manifest.md)). `install_items` in `engine/install.py` installs whatever is missing, links stow configs (`install_stow_config`), runs handlers, then the deduplicated `post_install:` hooks.
7. **Profile flow**: `pick_profile` → `install_profile` → writes `~/.dotfiles/.active-profile`. Manual flow: `install_manual` → no profile state written. Both live in `engine/machine.py`. `$DOTFILES_PROFILE` (set in `.localrc`) overrides the state file.
8. **Handlers**: Python ones are registered in `PYTHON_HANDLERS` (`engine/handlers.py`); any other name must be a function in `scripts/handlers/*.sh`, run alone through `scripts/handler-run.sh`. Bash handlers stay bash 3.2-safe (no `mapfile`, `declare -A`, `local -n`, `${x,,}`, `[[ -v`, `wait -n`), and the files only define functions.
9. **Prerequisites**: `ensure_homebrew`, `ensure_stow`, `ensure_omadot` in `engine/pkg.py` install what is missing. Stow and omadot are set up only when a link is actually missing.
10. **Idempotency**: All modules must be safe to re-run and should change nothing when nothing is missing. Leave a link that is already right alone (`fs.link_file`, `fs.ensure_link`), check before stowing, skip if already done. Handlers and hooks run once per process.
11. **1Password**: `core/op.py` handles multi-account secret resolution. `generate_mcp_configs` resolves only the servers the profile's `mcp:` block enables; when `op` is missing or fails, it drops enabled servers still containing `op://` rather than writing unresolved placeholders. The same set is written to every enabled harness: Grok's live `config.toml`, OpenCode's `opencode.json`, Claude's `~/.claude.json`, Antigravity's `mcp_config.json`.
12. OS-specific behaviour uses host facts (`engine/host.py`) in Python and `$OSTYPE` in shell.
13. Never replace `~/.bashrc` — only inject source line.
14. SSH config is generated (not symlinked) with OS-appropriate `IdentityAgent`. Only generated if `ssh-config` is in the active profile's `core_extras:` (or the manual picker selection).
15. `dot self install --dry-run` and `dot self update --dry-run` show what would happen without changing anything. To run a worktree's `bin/dot` for real, use a scratch `HOME`.

### Commands

1. `dot self install` (no args) runs core config, then `pick_profile` and `install_profile`/`install_manual` — the same flow as `./install.sh`.
2. `dot self install <name> [<name>...]` calls `install_items` — manifest-driven, resolves aliases like `op` → `1password-cli`, `nvim` → `neovim`. It refuses a harness the active profile doesn't list.
3. `dot self profile {list,show,use}` — state lives in `~/.dotfiles/.active-profile`.
4. `dot self lumos [disable|enable]` — machine-local skip list in `~/.dotfiles/.lumos-disabled`; `.commonrc` reads it on shell startup.
5. `dot self update` — phases in [architecture.md](architecture.md#dot-self-update). Path residue from retired tools is cleaned via tombstones — see [tombstones.md](tombstones.md). OS package upgrades are the shell function `pkgup`, not part of `dot` (`omarchy update` on Omarchy; brew/yay/apt elsewhere).
6. `dot self aliases` and `scripts/check-descriptions.sh` parse `functions.d/` and `.aliases` with the same `scripts/descriptions.awk`.
7. `dot project` (per-project agent files, profile, default branch) lives in `cli/src/dotcli/projects/`; the shared git plumbing is `cli/src/dotcli/core/git.py`.

## Modifying `.commonrc`

1. Keep it thin — only cross-platform config belongs here
2. Guard all sources: `[[ -f "$file" ]] && source "$file"`
3. Use `[[ -n "$BASH_VERSION" ]]` guards for interactive Bash features
4. Don't duplicate what Omarchy already provides (starship, mise, zoxide, history, bash-completion)
5. Keep `lumos` (`enable -f ... lumos`) at the very end so it wraps the finished prompt and keymap
