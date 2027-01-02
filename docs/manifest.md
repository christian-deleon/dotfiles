# manifest.yaml

Single source of truth for every installable item the dotfiles repo knows about. Each top-level key is an item name (e.g. `docker`, `alacritty`, `grok`). The installer reads this file to decide:

1. What items exist (used by the picker, `dot self install <name>`, and profiles)
2. How to install each item (binary install methods, config type, post-install hooks)
3. Whether each item is eligible on the current host (`requires:` predicates)

Profiles in `profiles/*.yaml` reference manifest items by name. See [docs/profiles.md](profiles.md).

## Schema

```yaml
<item-name>:
  description: string             # required — picker label, --help, docs
  install:                        # optional — present iff item has a binary install
    arch:    string|null          # pacman/yay package name
    apt:     string|null          # apt package name
    brew:    string|null          # homebrew formula (may include "--cask " prefix)
    dnf:     string|null          # dnf package name (Amazon Linux 2023)
    release: object|null          # prebuilt GitHub-style release binary (see below)
    script:  string|null          # filename in scripts/tools/, for custom installers
    command: string|null          # binary name for `command -v` check + CLI alias (default: <item-name>)
    check:   string|null          # "<root>:<relpath>" presence check for items with no command on PATH
  config:                         # optional — present iff item has a config side
    type:    stow|handler         # exactly two types
    package: string|null          # stow package override (only for type: stow); default <item-name>
    handler: string|null          # handler name (only for type: handler)
  post_install: [string]          # handler names to run after install (deduped across items)
  requires: [string]              # host predicates ANDed; default empty (eligible everywhere)
```

## Item kinds

The installer classifies items based on which blocks are present:

| Kind | Has `install`? | Has `config`? | Example |
|--------|---|---|------------|
| `tool` | yes | no | `docker`, `jq` |
| `config` | no | yes | `btop` |
| `bundle` | yes | yes | `alacritty`, `neovim`, `tmux` |

Picking a bundle item installs the binary **and** the config in one step.

## How an install runs

`install_items` (`cli/src/dotcli/engine/install.py`) handles every `dot self install`, profile install, and `dot self update` reconcile, and acts only on what is missing. `dot self install --dry-run [<item>...]` prints the plan without running it.

1. **Presence.** An item counts as installed when `install.command` (default: the item name) is on `PATH`, or the `install.check` path exists. Installed items are skipped unless `install.release.auto_update: true` is set (which `dot self update` checks against the latest release tag); for other release binaries, delete the binary and run `dot self install <item>` to fetch the latest.
2. **Install, by method:**
   - an item with a package for this host's manager (`arch`, `apt`, `brew`, `dnf`) joins one batched package-manager call, retried one package at a time if the batch fails;
   - otherwise `install.release` downloads the binary, falling back to `install.script` if the download fails;
   - otherwise `install.script` runs;
   - otherwise the item fails with "No install method".
3. **Configs**, in item order: a stow package is linked only when its `~/.config` link is missing or wrong; handlers run.
4. **`post_install` hooks**, deduplicated across the items, skipping items that failed.

Handlers and hooks run at most once per process, however many items name them. One failed item does not stop the rest; the run returns non-zero at the end.

### `install.check`

`<root>:<relpath>`, for items whose presence is a file rather than a command on `PATH`:

| Root | Directory |
|---|---|
| `xdg_config` | `$XDG_CONFIG_HOME` (default `~/.config`) |
| `xdg_data` | `$XDG_DATA_HOME` (default `~/.local/share`) |
| `xdg_state` | `$XDG_STATE_HOME` (default `~/.local/state`) |
| `xdg_cache` | `$XDG_CACHE_HOME` (default `~/.cache`) |
| `home` | `$HOME` |
| `apps` | `/Applications` (macOS app bundles) |

Examples: `lumos` uses `install.command: lumos.so` (installed to `~/.local/bin`); `alacritty` uses `apps:Alacritty.app/Contents/MacOS/alacritty` so the macOS cask counts as installed.

### `install.release`

Installs a prebuilt binary without sudo into `${DOTFILES_BIN_DIR:-~/.local/bin}` (mode 755). Implemented in `cli/src/dotcli/engine/release.py`.

```yaml
fzf:
  description: Fuzzy finder
  install:
    arch: fzf
    brew: fzf
    release:
      repo: junegunn/fzf
      asset: fzf-{version}-{os}_{arch}.tar.gz
      sums: fzf_{version}_checksums.txt
      arch: {x86_64: amd64, aarch64: arm64}
```

| Field | Meaning |
|---|---|
| `repo` | GitHub `owner/name`. The latest tag comes from the `/releases/latest` redirect (no rate-limited API); the file from `/releases/download/{tag}/<asset>`. |
| `asset` | File name in the release. |
| `latest` | URL used instead of `repo` to find the tag: the last path segment of its redirect, or its body when it does not redirect. For non-GitHub hosts. |
| `url` | Download URL used instead of `repo` + `asset`. |
| `bin` | Binary name, or a list of names (default: `install.command`, else the item name). |
| `sums` | Checksum file, as a name next to the download or a full URL, holding `<sha256>  <file>` lines or one bare hash. When set, a mismatch fails the install. |
| `os` | Supported OS (`linux`, `darwin`) → upstream name. Default `{linux: linux}`. |
| `arch` | Supported arch (`x86_64`, `aarch64`) → upstream name. Default: the same names. |
| `auto_update` | When `true`, `dot self update` checks the latest release tag and upgrades the binary in place if a newer version is available. |

Templates take `{version}` (the tag without a leading `v`), `{tag}`, `{os}` and `{arch}`; `sums` also takes `{asset}` (the downloaded file name). A host whose OS or arch is not in the maps fails with "no release for …". A `.tar.gz`, `.tgz`, `.tar.xz` or `.zip` download is searched for each `bin` at its top, one directory down, or in a `bin/` dir; any other download is the binary itself.

Prefer `install.release` for a tool that ships release binaries. Write an `install.script` only when the upstream installer does something a download cannot (e.g. `claude`, `mise`, `neovim`).

## Config types

Only two:

- **`stow`** — auto-stows from `<package>/.config/<package>/` (directory) or `<package>/.config/<package>.<ext>` (single file). Optional `package:` override lets the stow directory differ from the item name. Used for `btop`, `alacritty`, `tmux`, etc. Not used for `hypr` or `omarchy`.

- **`handler`** — calls a named handler: a Python one registered in `cli/src/dotcli/engine/handlers.py`, or a bash function in `scripts/handlers/*.sh`. Used for items that need imperative setup beyond stow: `grok`, `claude`, `antigravity`, and `topsoil` (AI harness installers), `cargo` (`~/.cargo/config.toml` outside XDG), `cargo-sweep` and `recall` (systemd user units), `netbird` (system service), `ollama` (system service drop-in), `windows-terminal` (Windows-side settings.json), `hypr` / `omarchy` (overlays into Omarchy-owned dirs).

Note: `opencode` and `tmux` are **`type: stow`** (with `post_install` hooks for OpenCode AI linking / MCP). They are not handlers.

The AI handlers are Python (`PYTHON_HANDLERS` in `engine/handlers.py`, code in `cli/src/dotcli/ai/`): `install_ai_grok`, `install_ai_opencode`, `install_ai_claude`, `install_ai_antigravity`, `install_ai_topsoil`, `generate_mcp_configs`. The rest are bash functions in `scripts/handlers/*.sh`, run one at a time through `scripts/handler-run.sh`:

| File | Functions |
|---|---|
| `scripts/handlers/cargo.sh` | `install_cargo_config`, `install_cargo_sweep_timer` (links `cargo-sweep/systemd/*` into `~/.config/systemd/user` and enables the timer) |
| `scripts/handlers/windows.sh` | `install_windows_terminal_config` |
| `scripts/handlers/alacritty.sh` | `alacritty_setup` (theme shim + macOS Nerd Font) |
| `scripts/handlers/neovim.sh` | `install_neovim_extras` |
| `scripts/handlers/desktop.sh` | `install_hypr_config`, `install_omarchy_config` |
| `scripts/handlers/gitea.sh` | `install_gitea_cli_login` (logs `gt` in from 1Password when it has no account for the host) |
| `scripts/handlers/netbird.sh` | `install_netbird_service` (on Arch enables the package's `netbird@main.service`; elsewhere registers the daemon with `netbird service install` when it is missing) |
| `scripts/handlers/ollama.sh` | `install_ollama_service` (copies the 64k-context env file and `ollama.service` drop-in into `/etc`, enables and starts the service, turns off the local model's draft predictor) |
| `scripts/handlers/pods.sh` | `install_pods_config` (sets BlueZ `Experimental = true`, which Pods' auto connect needs; links `pods/wireplumber/` so the desk mic stays the default input while plugged in, though Pods makes the AirPods mic default on connect) |
| `scripts/handlers/recall.sh` | `install_recall_timer` (links `recall/systemd/*` and enables `dot-recall.timer`) |
| `scripts/handlers/superwhisper.sh` | `install_superwhisper_config` (applies `superwhisper/config.json` through the `superwhisper` CLI) |

## CLI aliases

`dot self install <name>` accepts both canonical item names and the shorthand declared in `install.command` or `config.package`. Examples:

| You type | Resolves to |
|---|---|
| `dot self install op` | `1password-cli` (via `install.command: op`) |
| `dot self install rg` | `ripgrep` (via `install.command: rg`) |
| `dot self install nvim` | `neovim` (via `config.package: nvim`) |

Resolution is `plan.resolve` in `cli/src/dotcli/engine/plan.py`. No separate alias table to maintain.

## Predicates (`requires:`)

Each predicate is a host fact detected in `cli/src/dotcli/engine/host.py` (`DETECTORS`). Available today:

| Predicate | True when |
|---|---|
| `linux`    | not macOS |
| `darwin`   | macOS |
| `wsl`      | `/proc/version` contains "microsoft" |
| `amazonlinux` | `/etc/os-release` has `ID=amzn` |
| `omarchy`  | `/usr/share/omarchy/` (the package) or `~/.local/share/omarchy/` exists |
| `hyprland` | `Hyprland` command on PATH |
| `fprintd`  | `pam_fprintd.so` present in `/etc/pam.d/` |
| `x86_64`   | the CPU is x86-64 (`amd64` counts) |
| `aarch64`  | the CPU is 64-bit ARM (`arm64` counts), such as Apple silicon |

`requires:` is a list ANDed together. An empty list (or omitted field) means the item is eligible on every host.

## How to add a new item

1. **Add an entry to `manifest.yaml`** following the schema. Group similar items together (alphabetical is the existing convention).

2. **If `type: stow`**: create the stow package at `<item-name>/.config/<item-name>/` (directory) or `<item-name>/.config/<item-name>.<ext>` (single file). The installer auto-detects which form is in use.

3. **If `type: handler`**: add the handler function to the appropriate file in `scripts/handlers/` (found by name, no registration), or a Python one to `PYTHON_HANDLERS`. Reference it by name in `manifest.yaml`.

4. **If no package covers a host**: add an `install.release` entry when upstream publishes release binaries. Only for a custom installer, drop a script at `scripts/tools/install-<item-name>.sh` and reference it via `install.script`.

5. **If the item is host-restricted**: add a `requires:` list with the appropriate predicates. Add a new predicate (below) if none of the existing ones fit.

6. **Verify**: `bash scripts/check.sh` (its `dot self check` validates the manifest) and `bin/dot self install --dry-run <name>` should succeed. `dot self install <name>` should install your new item.

## How to add a new predicate

1. Add a detector for `<name>` to `DETECTORS` in `cli/src/dotcli/engine/host.py` (a function returning `bool`), with a test in `cli/tests/engine/test_host.py`.
2. Add `<name>` to `PREDICATES` in `cli/src/dotcli/engine/model.py`; the loaders reject predicates not listed there.
3. If it implies an OS or package manager, add it to `_LINUX_PREDICATES` / `_PREDICATE_PMS` in `engine/check.py` so `dot self check` can warn about missing install methods.
4. Use it via `requires: [<name>]` in any manifest item or profile.
