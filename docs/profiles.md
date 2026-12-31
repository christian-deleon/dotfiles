# Profiles

A **profile** is a curated set of manifest items + core extras for a specific machine context. Profiles live in `profiles/*.yaml` and are hand-authored — `./install.sh` reads them, the picker shows the ones compatible with the current host, and picking one installs everything end-to-end.

Profiles are read-only at runtime: the installer never edits them. To change what a profile installs, edit the YAML and commit.

## Why profiles

Tools-and-configs as a flat picker works, but a fresh machine forces you to remember "what did I install last time?" Profiles answer that with a name. `./install.sh` → pick `omarchy-personal` (or whatever) → ten minutes later your machine is set up the same as the last one with that profile.

Profiles also encode environment context: a profile that requires WSL is listed after the compatible ones on a macOS box, marked `(not detected: wsl)`. The picker shows every profile, then the manual fallback, so a host that detection gets wrong can still pick the one it wants.

## Schema

```yaml
name: string                # must match filename without .yaml
description: string         # one-line summary, shown in picker
requires: [string]          # host predicates ANDed; profile hidden if any fail
core_extras: [string]       # subset of installer core-extras (see below)
items: [string]             # manifest.yaml keys to install
ai:
  default: string           # default AI harness (claude | grok | opencode | antigravity | topsoil)
mcp:
  enable: [string]          # MCP servers from ai/mcp-servers.json.tpl
  override:                 # per-server launch-field patches
    <server>: {command, args, env, url, headers, type}
models:                     # replaces ai/models.yaml entries on this machine
  <job>:
    <harness>: {model, effort}
git:                        # optional author identity for the git-config extra
  name: string
  email: string
```

### `requires:`

A list of host predicates that must all pass on the current host for the profile to install without `--force`. If any predicate fails, the picker still lists the profile, after the compatible ones, labeled with what was not detected; picking it installs it anyway (see [Forcing an undetected profile](#forcing-an-undetected-profile)). Available predicates: `linux`, `darwin`, `wsl`, `amazonlinux`, `omarchy`, `hyprland`, `fprintd`, `sandbox`, `x86_64`, `aarch64` (inside a Docker Sandbox; host facts in `cli/src/dotcli/engine/host.py`).

Examples:
- `requires: [omarchy]` — Omarchy-only
- `requires: [wsl]` — WSL-only
- `requires: [darwin]` — macOS-only
- `requires: []` (or omitted) — eligible everywhere

### `core_extras:`

Profile-authoritative list of installer core extras to run. Replaces the pre-selected picker for profile-based installs. Available names:

| Name | What it does |
|---|---|
| `git-submodules`   | Initialize `.ssh` and `.tmux/plugins/tpm` submodules |
| `git-config`       | Symlink `.gitconfig`, write `~/.gitconfig.local` (name/email from the profile's `git:` block or prompts; signing is prompted) |
| `ssh-config`       | Generate `~/.ssh/config` with the OS-appropriate 1Password IdentityAgent |
| `ai-tool`          | Write `AI_TOOL` / `AI_TOOL_RESUME` into `~/.localrc` from `ai.default` (only if `~/.localrc` has no `AI_TOOL`) |
| `omarchy-themes`   | Pick Omarchy theme submodules to install |
| `default-terminal` | Set Alacritty as Omarchy's default terminal |

Profiles include only what makes sense for their environment. Example: an `omarchy-personal` profile lists `omarchy-themes` and `default-terminal`; a `wsl-personal` profile doesn't.

### `items:`

List of manifest.yaml top-level keys, passed together to `install_items`, which installs only what is missing (one package-manager call for all missing packages) and links configs in list order. Items whose `requires:` aren't met on the host are skipped with a warning (so it's safe to include host-conditional items in a multi-platform profile, even though the typical pattern is one profile per host context).

Aliases (e.g. `nvim` for `neovim`, `op` for `1password-cli`) are accepted but canonical names are preferred for clarity.

The AI harness items (`claude`, `grok`, `opencode`, `antigravity`, `topsoil`) also gate which harnesses get configured: only listed ones receive skills, agents, rules, MCP, and `dot ai env` links. With an active profile, `dot self install <harness>`, `install_items`, and the manual picker refuse a harness the profile doesn't list. `omarchy-personal` lists all five; the other personal profiles and `dev-server` list the original four; `wsl-work` lists `grok`, `opencode` and `topsoil`.

### `ai:`

`default` — the machine harness `tav` / `wtc` / `wta` launch when the project has none of its own. Must be one of the profile's harness items. The `ai-tool` core extra and `dot self update` write it into `~/.localrc` only when `~/.localrc` has no `AI_TOOL`; `dot ai tool` overrides. `dot project harness` sets a project's own. Personal profiles use `claude`; `wsl-work` uses `topsoil`.

### `mcp:`

The only source of which MCP servers run. Without a profile or without this block, the roster's `"default": true` servers (context7, firecrawl) are used.

- `enable` — roster names from `ai/mcp-servers.json.tpl`, written to every enabled harness. Unknown names warn.
- `override.<server>` — patches `command`, `args`, `env`, `url`, `headers`, `type`. A `command` without `args` drops the roster's args. Applied before 1Password injection and `$HOME` expansion. A linked env's `agent-files/env/<name>/mcp.json` is merged onto the roster before this (see [dot-agent.md](dot-agent.md)); do not put work-only hosts or tokens in the profile.

```yaml
mcp:
  enable: [context7, firecrawl, kubernetes]
  override:
    kubernetes:
      command: kubernetes-mcp-server   # Ubuntu npm wedges `npx @latest`
```

### `models:`

Same shape as `ai/models.yaml`. Each `<job>.<harness>` entry replaces that whole entry (an omitted `effort` means none); jobs and harnesses not named keep the shared values. See [ai.md](ai.md#models-per-job).

```yaml
models:
  plan:
    grok: { model: us-gov.xai.grok-4.7 }
    opencode: { model: amazon-bedrock-gov/work-grok-4.7, effort: xhigh }
```

### `git:`

Optional. `name` and `email` are both required when the block is present. The `git-config` extra uses them instead of prompting for a name and email; it still asks about commit signing, since the key is per machine. Profiles without the block prompt as before, so work profiles can leave it out. The values are committed to a public repo, so use the address you already publish in commits.

```yaml
git:
  name: Ada Lovelace
  email: ada@example.com
```

An existing `~/.gitconfig.local` is never overwritten silently: the install asks "Reconfigure Git settings?" and backs the old file up.

## Authoring a new profile

1. Copy the template:
   ```bash
   cp profiles/_template.yaml profiles/<your-machine>.yaml
   ```
   The template lives in `profiles/` but is filtered out of the picker by filename convention (any file starting with `_` or `.` is ignored).

2. Edit `name:` to match the filename (without `.yaml`).

3. Set `requires:` to the predicates that must pass on the target host(s). If the profile is for one specific environment (e.g. macOS dev box), pick the tightest predicate (`darwin`). If multiple, list them all (ANDed).

4. Pick `core_extras:` — only the ones that make sense for this environment.

5. Pick `items:` — a list of manifest keys. The canonical reference is `manifest.yaml` itself.

6. Test: on a host that satisfies `requires:`, run `./install.sh` and confirm the profile appears in the picker. Pick it; verify the install runs end-to-end. Run `dot self profile show` to confirm `.active-profile` was written.

## Active profile state

The installer (and `dot self profile use`) writes the picked profile name to `~/.dotfiles/.active-profile` — a single-line, gitignored file. `.commonrc` reads it on shell startup and exports `DOTFILES_PROFILE` so scripts can branch on it; `dot` re-reads the file, so `dot self profile use` takes effect without a new shell.

To force a specific profile on a machine without re-running the installer, set `DOTFILES_PROFILE=<name>` in `~/.localrc`; this takes precedence over `.active-profile`.

`dot self lumos disable` records the active profile in gitignored `~/.dotfiles/.lumos-disabled`. New interactive shells skip loading Lumos while that profile is active. `dot self lumos enable` clears it; `dot self lumos` prints on or off. The plugin stays installed. Other profiles on the same machine keep loading it. Already-open shells keep whatever they started with.

`machine.install_profile` exports `DOTFILES_PROFILE=<name>` for the duration of the install, so `dot self profile use X` and fresh installs see X. It refuses if `~/.localrc` pins a different `DOTFILES_PROFILE`.

## Drift handling (`dot self update`)

When a profile is active, `dot self update` reconciles missing items: it passes the profile's `items:` list to `install_items`. Grok always upserts `grok/.grok/base.toml` into live `~/.grok/config.toml`, then upserts `grok/.grok/overlays/<profile>.toml` when that overlay exists (Grok-only settings, e.g. `wsl-work` pins org Bedrock; personal profiles have none). The overlay wins on conflict. MCP comes from the profile's `mcp:` block, not the overlay. Idempotent — already-installed items and correct links are no-ops; new items get installed. Binaries are not upgraded: an item whose command is on `PATH` counts as installed. **Removed profile items are not uninstalled by reconcile** (add-only), so package-manager packages stay until you remove them yourself.

Residue from **retired** tools (paths we used to create) is handled separately by **tombstones** — `apply_tombstones` runs on every `dot self update` and removes paths listed in `tombstones.yaml` if they still exist. See [tombstones.md](tombstones.md).

If no profile is active (e.g. you used Manual mode), `dot self update` skips item reconciliation entirely — it still pulls dotfiles, updates submodules, applies tombstones, and refreshes AI configs.

## Unattended install

`./install.sh --profile <name>` runs the core config and then that profile with no picker, for provisioning tools such as Ansible. With no terminal it never prompts. Re-running it is safe: installed tools are skipped, links that are already right are left alone, and `.active-profile` is rewritten. It exits non-zero if the profile is unknown, its `requires:` fail (unless `--force`), or any item failed. `dot self install --dry-run --profile <name>` shows the plan first.

With no terminal, the `git-config` extra links `~/.gitconfig` and leaves an existing `~/.gitconfig.local` as it is. If there is none, it writes one from the profile's `git:` block (no signing); a profile without that block leaves the file to the provisioner. A profile without the `ssh-config` extra skips the `.ssh` submodule.

## Manual mode

The picker always includes "Manual selection" as the last option. Picking it shows the core-extras picker (host-appropriate defaults pre-selected) and then the full item picker. No active-profile state is written — manual mode is ephemeral.

Useful for: ad-hoc installs, recovery, experimenting before committing to a profile.

## Forcing an undetected profile

When detection is wrong (a VM, an unusual image), pick the profile anyway:

```bash
dot self install                              # picker: undetected profiles are listed last
dot self install --profile omarchy-personal --force
dot self profile use omarchy-personal --force
dot self install --dry-run --profile omarchy-personal --force   # the plan first
```

The host then treats that profile's `requires:` as met, so items with the same `requires:` install too. The override is recorded next to `.active-profile` in `.active-profile-forced` (gitignored), so `dot self update`, `dot self profile show` and `dot self doctor` keep treating the profile as compatible. Installing any profile without needing the override clears it. `--force` needs `--profile`; it never skips a `DOTFILES_PROFILE` pin.

## Switching profiles

```bash
dot self profile list             # show profiles with compat/active markers
dot self profile show             # print the currently active profile
dot self profile use <name>       # switch active profile + reconcile
dot self lumos                    # whether new shells load Lumos for the active profile
dot self lumos disable            # skip Lumos on this machine for the active profile
dot self lumos enable             # load Lumos again
```

`dot self profile use` aborts if the requested profile's `requires:` aren't met on the host, unless you pass `--force`. There's no `dot self profile save` — profiles are hand-authored by intent.

## Cross-references

- Manifest schema: [docs/manifest.md](manifest.md)
- Predicate definitions: `cli/src/dotcli/engine/host.py`
- Profile installer: `cli/src/dotcli/engine/machine.py:install_profile`
- Profile picker: `cli/src/dotcli/engine/machine.py:pick_profile`
- Drift reconciliation: `cli/src/dotcli/engine/update.py:reconcile_profile`
