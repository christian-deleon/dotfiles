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
5. `dot` CLI auto-parses every fragment in `functions.d/`.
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
2. For `config.type: stow`: create the stow package at `<item>/.config/<item>/`. For `config.type: handler`: add the function to the appropriate file in `scripts/handlers/`.
3. For hosts with no package, prefer an `install.release` entry (GitHub-style release binary). Write `scripts/tools/install-<item>.sh` and reference it via `install.script` only for a custom installer. See [manifest.md](manifest.md#installrelease).
4. Test: `dot install <item>`.
5. Update `README.md` tool list if appropriate.

## Retiring a tool or config (tombstones)

Profile reconcile is **add-only** — dropping an item from `profiles/*.yaml` does not delete it from machines. Stow packages also get dangling-symlink cleanup when the package dir leaves the repo. For anything else (script installs, XDG data/cache/state, home files):

1. Remove the package / manifest entry / profile items as usual.
2. Add a **tombstone** to `tombstones.yaml` listing residue paths (see [tombstones.md](tombstones.md)).
3. `yq '.' tombstones.yaml` parses; names are single path segments only.
4. On each machine, `dot update` runs `apply_tombstones` and deletes those paths if present.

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
> **Hyprland / Omarchy:** do not stow `~/.config/hypr` or `~/.config/omarchy`. Edit `hypr/overlays/` or `hypr/scripts/` (or `omarchy/` themes/branding) and run `dot install hypr` / `dot install omarchy` (or `dot update`) so the handler copies them in.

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
5. **Stow it** once the change has landed and `dot update` has pulled it into `~/.dotfiles` — creates the `~/.config/<pkg>` symlink:
   ```bash
   omadot put <pkg>
   ```

**To import an existing `~/.config/<pkg>/` into the dotfiles repo** (only if it already exists and isn't stowed):

1. Copy it into your worktree: `mkdir -p <pkg>/.config && cp -r ~/.config/<pkg> <pkg>/.config/`. Not `omadot get`: it writes into production `~/.dotfiles`, and those untracked files would block the `dot update` pull once the same files land.
2. Follow steps 2–5 above

**Do NOT:**
- Write files directly to `~/.config/<pkg>/` — they won't be tracked by git
- Use `omadot get`: it writes into production `~/.dotfiles` (copy into your worktree instead)
- Use `omadot put --all`

## Modifying `install.sh`, `dot.sh` and `scripts/lib/`

`install.sh` is only the bootstrap; shared code lives in the modules behind `scripts/lib.sh` (layout in [architecture.md](architecture.md#library--scriptslibsh)). Put new shared functions in the matching `scripts/lib/<module>.sh`, not in `install.sh` or `dot.sh`.

1. **bash 3.2, jq 1.6.** `install.sh`, `dot.sh`, `scripts/lib*`, the handlers and `scripts/dot/*` run under macOS `/bin/bash`: no `mapfile`, `declare -A`, `local -n`, `${x,,}`, `[[ -v`, `wait -n`.
2. **Definitions only.** Library modules and handlers define functions and globals; sourcing them must not do work.
3. **Logging**: `_info`, `_success`, `_warn`, `_error` from `scripts/lib/log.sh`. Record each change made on disk with `note_change "<what>"` so the `dot update` summary lists it.
4. **Prompts** only behind `_interactive` (stdin and stdout are a terminal). `./install.sh --profile <name>` must complete with no terminal attached. Homebrew auto-installs on macOS.
5. **Core config**: `run_core_config()` in `install.sh` always runs — link cleanup, tombstones, shell config, dot CLI. Don't add anything here that depends on external services or could fail on a restricted machine.
6. **Core extras**: one row each in the `_CORE_EXTRAS` table in `scripts/lib/core.sh` (`name|installer|preselect|description`). Profiles list them via `core_extras:`; manual mode shows `run_core_extras_picker()` with the rows whose `preselect` predicates pass already selected.
7. **Items**: declared in `manifest.yaml` (see [manifest.md](manifest.md)). `install_items` in `scripts/lib/engine.sh` installs whatever is missing, links stow configs (`install_stow_config`), runs handlers, then the deduplicated `post_install:` hooks.
8. **Profile flow**: `select_profile` → `install_from_profile <name>` → writes `~/.dotfiles/.active-profile`. Manual flow: `install_manual` → no profile state written. Both live in `scripts/lib/core.sh`.
9. **Handlers** live in `scripts/handlers/*.sh` and are sourced by `scripts/lib.sh`. Handler functions are referenced from manifest by name; the engine checks them with `declare -F` before calling.
10. **Prerequisites**: `ensure_homebrew()`, `ensure_yq()`, `ensure_jq()`, `ensure_stow()`, `ensure_omadot()`, `ensure_gum()` in `scripts/lib/pkg.sh` install what is missing. Stow and omadot are set up only when a link is actually missing.
11. **Idempotency**: All modules must be safe to re-run and should change nothing when nothing is missing. Leave a link that is already right alone (`link_file`, `ensure_link`), check before stowing, skip if already done. Wrap a handler or hook that several items name in `run_once`.
12. **1Password**: `op_inject_multi()` (`scripts/lib/data.sh`) handles multi-account secret resolution. `generate_mcp_configs` resolves only the servers the profile's `mcp:` block enables; when `op` is missing or fails, its local `drop_op_servers` jq filter strips enabled entries still containing `op://` rather than writing unresolved placeholders. The same set is written to every enabled harness: Grok's live `config.toml`, OpenCode's `opencode.json`, Claude's `~/.claude.json`.
13. OS-specific paths must use `$OSTYPE` detection (or a `host_has` predicate).
14. Never replace `~/.bashrc` — only inject source line.
15. SSH config is generated (not symlinked) with OS-appropriate `IdentityAgent`. Only generated if `ssh-config` is in the active profile's `core_extras:` (or the manual picker selection).
16. Test with `bash -n` on every changed file and `./install.sh --help`.

### `dot.sh`

1. Sources `scripts/lib.sh`, then `scripts/dot/{agent,brew,help,theme}.sh` for those subcommands.
2. `dot install` (no args) calls `select_profile` then `install_from_profile`/`install_manual` — same flow as `./install.sh`, without core config.
3. `dot install <name> [<name>...]` calls `install_items` — manifest-driven, resolves aliases like `op` → `1password-cli`, `nvim` → `neovim`. `dot install <harness>` refuses a harness the active profile doesn't list.
4. `dot profile {list,show,use}` — `manage_profile` dispatcher. State lives in `~/.dotfiles/.active-profile`; `read_active_profile` prefers the `$DOTFILES_PROFILE` env override (set in `.localrc` to force).
5. `dot update` — phases in [architecture.md](architecture.md#dot-update). Path residue from retired tools is cleaned via tombstones — see [tombstones.md](tombstones.md). OS package upgrades are the shell function `pkgup`, not part of `dot` (`omarchy update` on Omarchy; brew/yay/apt elsewhere).
6. `dot help` and `scripts/check-descriptions.sh` parse `functions.d/` and `.aliases` with the same `scripts/descriptions.awk`.
7. Keep brew commands as-is (macOS only).

## Modifying `.commonrc`

1. Keep it thin — only cross-platform config belongs here
2. Guard all sources: `[[ -f "$file" ]] && source "$file"`
3. Use `[[ -n "$BASH_VERSION" ]]` guards for interactive Bash features
4. Don't duplicate what Omarchy already provides (starship, mise, zoxide, history, bash-completion)
5. Keep `lumos` (`enable -f ... lumos`) at the very end so it wraps the finished prompt and keymap
