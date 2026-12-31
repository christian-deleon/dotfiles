# Shell Functions Reference

This document provides a reference for all custom shell functions available in this dotfiles repository.

## General

### `chromium-agent [args...]`

Open the dedicated agent Chromium (`~/.config/chromium-agent`). Full browser — install 1Password and other extensions here; Playwright MCP uses the same profile. Daily Chromium can stay open. Close this window before an agent drives the browser (profile lock). Also in Walker as **Chromium Agent**.

```bash
chromium-agent
chromium-agent https://start.1password.com
```

### `dot [args...]`

Runs the `dot` CLI, then after `dot self update` re-sources `~/.aliases`, `~/.functions` and `completions.d/` in the current shell, so commands the update added work right away. It keeps `dot`'s exit status. Environment, prompt and history settings in `.commonrc` still need a new shell, and commands the update removed stay defined until then.

### `mkd <directory>`

Create a new directory and immediately cd into it.

```bash
mkd ~/projects/new-app
```

### `cdr [subdirectory]`

Change to the root directory of the current git repository. Optionally cd into a subdirectory relative to the repo root.

```bash
cdr              # Go to repo root
cdr src/app      # Go to repo_root/src/app
```

### `clocg [args...]`

Run cloc (Count Lines of Code) with automatic git integration. If `.gitignore` exists in the current directory, automatically uses `--vcs=git` to respect gitignore rules. Always formats output with thousands delimiter and alignment.

```bash
clocg .                    # Count current directory (respects .gitignore if present)
clocg --exclude-dir=vendor # Additional options still work
clocg src/                 # Count specific directory
```

### `pk` \*

Pick processes from `ps` with fzf and kill them. Sorted by PID; type to fuzzy-match any column (user, %cpu, command, …). `TAB` to multi-select. `ENTER` sends `SIGTERM`; `Ctrl-K` sends `SIGKILL` for unresponsive processes.

```bash
pk       # picker — ENTER for TERM, Ctrl-K for KILL
```

### `hdf` \*

Delete entries from your shell history with fzf. Lists `history` (most recent first); type to fuzzy-match, `TAB` to multi-select, `ENTER` to forget the selected lines. Deletes highest-offset-first so removals don't renumber pending ones, then persists with `history -w`. bash only (uses `history -d`). For *searching* history, use fzf's `Ctrl-R`.

```bash
hdf      # picker — TAB to mark lines, ENTER to delete them
```

---

### `histdedup` \*

Collapse duplicate commands in your saved history via `lumos dedup-history`, keeping the most recent copy of each (with its timestamp; trailing space is ignored) and dropping lines that match `HISTIGNORE`. New shells already deduplicate `~/.bash_history` automatically during `lumos init` at the end of `~/.commonrc` (skipped via `.mtime` stamp when unchanged), so `histdedup` is only needed to clean a shell that was *already* open. The rewrite is abandoned if a sibling shell appended to the file meanwhile, and only the current shell's in-memory recall is refreshed so per-terminal history isolation is preserved.

```bash
histdedup
```

---

### `pkgup`

Full OS package update and cleanup for the current host. Detects the package manager inline. On Omarchy this is `omarchy update`, not a raw `pacman`/`yay -Syu` — Omarchy's alpm hook aborts direct system upgrades.

| Host | What runs |
|------|-----------|
| Omarchy | `omarchy update` (pass `-y` for unattended) |
| macOS | `brew update && brew upgrade && brew cleanup && brew doctor` |
| Arch + `yay` (not Omarchy) | `yay -Syu --noconfirm` then `yay -Yc --noconfirm` |
| Arch + pacman only | `sudo pacman -Syu --noconfirm` |
| Debian/Ubuntu | `apt-get update && upgrade && autoremove && autoclean` |
| Amazon Linux / Fedora (`dnf`) | `dnf upgrade -y && dnf autoremove -y` |

Not part of `dot self update` — that command only refreshes this repo (pull, submodules, profile, AI configs). Use both when you want a full maintenance pass: `dot self update && pkgup`.

```bash
pkgup      # omarchy update on Omarchy; brew/yay/apt/dnf elsewhere
pkgup -y   # omarchy update -y (ignored on other hosts)
```

---

## Kubernetes

Functions marked with \* support fzf for interactive selection when no arguments are provided.

### `kcs [config]` \*

Set the current kubeconfig. If no argument provided, uses fzf to select from `~/.kube/` configs.

```bash
kcs              # Interactive selection
kcs prod-config  # Direct selection
```

### `kca`

Set all kubeconfigs by merging all files in `~/.kube/` directory.

```bash
kca
```

### `kcu`

Unset the current kubeconfig (clears KUBECONFIG environment variable).

```bash
kcu
```

### `kn [namespace]` \*

Set the namespace for the current context. If no argument provided, uses fzf to select.

```bash
kn               # Interactive selection
kn production    # Direct selection
```

### `kc [context]` \*

Switch kubectl context. If no argument provided, uses fzf to select.

```bash
kc               # Interactive selection
kc prod-cluster  # Direct selection
```

### `k9 [-c context] [-n namespace]` \*

Launch k9s against a context. Without `-c`, uses fzf to select a context. Without `-n`, uses fzf to select a namespace against the chosen context (ESC to skip / all namespaces). Runs `k9s --context <name> [-n <namespace>]`.

```bash
k9                          # Pick context, then namespace
k9 -c prod-cluster          # Direct context, pick namespace (ESC for all)
k9 -c prod-cluster -n kube-system  # Direct context and namespace
```

Tab completion: see [Tab completion](#tab-completion).

### `kcd` \*

Delete one or more kubectl contexts and their now-orphaned cluster/user entries. Opens fzf in multi-select mode (TAB to mark, ENTER to confirm), then prompts before deleting. After removing the selected contexts, it deletes each associated cluster and user **only if no remaining context still references it** (shared entries are kept). Requires `jq`.

```bash
kcd              # Mark contexts with TAB, confirm, delete contexts + orphans
```

### `kpa [pattern]`

Get all pods in all namespaces except kube-system, flux-system, and metallb-system. Optionally filter by pattern.

```bash
kpa              # All pods
kpa nginx        # Filter for "nginx"
```

### `ktns [namespace]` \*

Get cumulative CPU and Memory usage of all pods in a namespace. If no namespace provided, uses fzf to select or uses current context.

```bash
ktns             # Interactive or current context
ktns production  # Specific namespace
```

### `ktnsa`

Get CPU and Memory usage for all namespaces.

```bash
ktnsa
```

### `kl [namespace] [pod] [container]` \*

Get logs from a pod. Any positional you omit is picked via fzf; any you pass skips its picker. Pass `""` to skip namespace (use current context) while still specifying pod/container.

```bash
kl                          # fzf everything in current namespace
kl production               # fzf pod + container in 'production'
kl production api-7d9c      # that pod, fzf container if multi
kl production api-7d9c app  # fully specified, no picker
kl "" api-7d9c              # current ns, that pod
```

### `ke [namespace] [pod] [container]` \*

Exec into a pod (opens `/bin/sh`). Same positional/fzf semantics as [`kl`](#kl-namespace-pod-container-).

```bash
ke                          # fzf everything in current namespace
ke production api-7d9c app  # fully specified, no picker
```

### `kdp [namespace]` \*

Describe a pod. Uses fzf to select pod.

```bash
kdp              # Current namespace
kdp production   # Specific namespace
```

### `kdelp [namespace]` \*

Delete a pod with confirmation prompt. Uses fzf to select pod.

```bash
kdelp            # Current namespace
kdelp production # Specific namespace
```

### `kdd [namespace]` \*

Describe a deployment. Uses fzf to select deployment.

```bash
kdd              # Current namespace
kdd production   # Specific namespace
```

### `ks [namespace|replicas] [replicas]` \*

Scale a deployment. Uses fzf to select deployment. Prompts for replica count if not provided.

```bash
ks               # Interactive: select deployment, input replicas
ks 3             # Select deployment, scale to 3
ks production 5  # In production namespace, scale to 5
```

## Flux

### `fx` \*

Unified picker over every reconcilable Flux resource in the cluster — Kustomizations, HelmReleases, and Sources (Git, Helm, OCI, Bucket) — with `kubectl describe` preview. One picker, four actions via keybinds:

- **`ENTER`** — `flux reconcile` the highlighted resource
- **`Ctrl-S`** — `flux suspend` (pause reconciliation)
- **`Ctrl-R`** — `flux resume`
- **`Ctrl-E`** — `flux events --for=Kind/name` (recent events for the resource)

```bash
fx    # picker — ENTER reconcile / Ctrl-S suspend / Ctrl-R resume / Ctrl-E events
```

### `fpush [git-push-args...]`

Push the current branch, then reconcile any Flux `GitRepository` whose `.spec.url` matches the local repo's `origin`, and cascade to every Kustomization that references that source. Matches by normalized URL (strips scheme, user, `.git`, trailing `/`; converts `git@host:owner/repo` ↔ `https://host/owner/repo`); falls back to repo basename when no exact URL match. Operates against the current kubeconfig context. Requires `kubectl`, `flux`, and `jq`.

```bash
fpush                  # git push, then source + kustomization reconcile
fpush -u origin feat   # arguments forward to git push
```

---

## Skaffold

### `sk` \*

Picker over **every** Skaffold config reachable from cwd, paired with each config's profiles (plus a `(no profile)` row per config). Discovery is content-based — any YAML containing `apiVersion: skaffold/` qualifies, so it catches configs that aren't literally named `skaffold.yaml` (e.g. `infra/skaffold/athenis-engine.yaml`). Uses `git ls-files` inside a repo (fast + gitignore-aware), falls back to `find` otherwise. Preview shows the selected profile's patch — or the base config with `.profiles` stripped for `(no profile)`.

One picker, five actions via keybinds:

- **`ENTER`** — `skaffold dev` (main inner loop)
- **`Ctrl-D`** — `skaffold debug`
- **`Ctrl-R`** — `skaffold run` (one-shot build + deploy)
- **`Ctrl-B`** — `skaffold build`
- **`Ctrl-X`** — `skaffold delete`

Needs `yq` (Python yq or mikefarah's Go yq) and `jq`. Selection runs `skaffold <verb> -f <path> [-p <profile>]`, so it works from anywhere within the project. Configs imported by another via `requires:` still appear in the picker — target them when you want to iterate on a single module standalone.

```bash
sk    # picker — fuzzy-search by path or profile
```

---

## AWS

All `ssm*` functions auto-pick an instance via fzf when the first positional argument isn't an instance ID (matched against `^i-[0-9a-f]+$`). `-p` overrides `AWS_PROFILE`; `-r` overrides `AWS_REGION`. Instances need the SSM agent running and an IAM role with `AmazonSSMManagedInstanceCore`. Requires the `aws` CLI plus the Session Manager plugin.

### `ssm [-p profile] [-r region] [instance-id]`

Open an SSM Session Manager shell on an EC2 instance. Uses IAM auth (no SSH key, no public IP, no open port 22 required).

```bash
ssm                                              # fzf-pick → session
ssm i-0abc123def456789a                          # explicit instance
ssm -p myprofile -r us-west-2                    # fzf-pick in a specific profile/region
AWS_PROFILE=myprofile ssm                        # env var instead of flag
```

### `ssmpf [-p profile] [-r region] [instance-id] <local-port> [remote-port]`

Forward `localhost:<local-port>` to a port *on the SSM instance itself*. Use this when something is listening on the EC2 (e.g. a process bound to `127.0.0.1:8080` on the instance). If `<remote-port>` is omitted, it defaults to `<local-port>`.

```bash
ssmpf 80                                        # fzf-pick → localhost:80 → instance:80
ssmpf 9000 3000                                 # fzf-pick → localhost:9000 → instance:3000
ssmpf i-0abc123def456789a 80                    # explicit
```

### `ssmpfh [-p profile] [-r region] [instance-id] <remote-host> <remote-port> [local-port]`

Forward through the SSM instance to a *different* host the instance can reach (private RDS, internal ALB, etc.). The EC2 acts as a jump box but no SSH is required. If `<local-port>` is omitted, it defaults to `<remote-port>`.

```bash
# fzf-pick a bastion instance, then localhost:5432 → RDS endpoint:5432
ssmpfh mydb.cluster-xyz.us-east-1.rds.amazonaws.com 5432
# then: psql -h localhost -p 5432 ...

# explicit instance
ssmpfh i-0abc123def456789a mydb.cluster-xyz.us-east-1.rds.amazonaws.com 5432
```

### `ssmrun [-p profile] [-r region] [instance-id] '<command>'`

Run a shell command on an EC2 instance via SSM Run Command and print its stdout. Waits for completion before returning. Useful when you want a one-off command output without opening an interactive session.

```bash
ssmrun 'systemctl status nginx'                  # fzf-pick → run
ssmrun i-0abc123def456789a 'df -h'               # explicit
```

### `eksc [-p profile] [-r region] [-a alias] [cluster-name]` \*

Update your kubeconfig for an EKS cluster (`aws eks update-kubeconfig`). If no cluster name is given, fzf-picks from `aws eks list-clusters`. The config is merged into your default `~/.kube/config`; `--alias` sets the context name (switch to it later with `kc`). If `-a` isn't passed, you're prompted for an alias defaulting to the cluster name. `-p` overrides `AWS_PROFILE` (only sent when passed); `-r` overrides `AWS_REGION`.

```bash
eksc                                             # fzf-pick → prompt alias → merge
eksc -a prod                                     # fzf-pick, context alias "prod"
eksc -p myprofile -r us-west-2 my-cluster        # explicit cluster + profile/region
kc prod                                          # switch to it afterwards
```

---

## Git

### `gc <repo-url>`

Git clone and cd into the cloned directory.

```bash
gc git@github.com:user/repo.git
```

### `gcc <repo-url>`

Git clone, cd into directory, and open in Cursor editor.

```bash
gcc git@github.com:user/repo.git
```

### `gcv <repo-url>`

Git clone, cd into directory, and open in VS Code.

```bash
gcv git@github.com:user/repo.git
```

### `gs`

Git status with short output.

```bash
gs
```

### `gi [templates...]`

Generate .gitignore file using gitignore.io API. Automatically includes vim, macos, and visualstudiocode templates. Accepts comma-separated templates. Prompts before overwriting existing .gitignore.

```bash
gi                    # Just defaults (vim, macos, visualstudiocode)
gi python,node        # Python + Node + defaults
gi "go, docker"       # Go + Docker + defaults
```

### `gcb <repo-url>`

Clone a git repository as a bare repo for worktree workflows. Clones into `<repo>/.git`, configures remote fetch, and cds into the repo directory.

```bash
gcb git@github.com:user/repo.git
# Creates repo/.git, cds into repo/
```

---

## 1Password

### `opl`

Login to 1Password CLI.

```bash
opl
```

---

## Sudo

Temporary passwordless sudo for agent/automation workflows. Grants `NOPASSWD: ALL` to the current user via a drop-in in `/etc/sudoers.d/`, with a systemd transient timer that auto-removes the grant and wipes the sudo timestamp cache when it fires. Linux + systemd only.

### `sudo-grant [duration]`

Grant temp NOPASSWD sudo with auto-expire. Duration defaults to `10m`; accepts `30s`, `10m`, `1h`, `2d`, or a bare integer (treated as minutes). Calling again replaces the pending revoke with a fresh timer. The grant itself requires entering your password once (it edits sudoers).

```bash
sudo-grant            # 10 minutes
sudo-grant 30         # 30 minutes
sudo-grant 1h         # 1 hour
```

### `sudo-revoke`

Revoke temp NOPASSWD sudo immediately. Removes the drop-in, cancels the pending timer, and wipes `/run/sudo/ts/$USER` so the timestamp cache can't keep sudo passwordless after the grant is gone.

```bash
sudo-revoke
```

---

## Tmux

### `tav [-t|--tool <ai-cmd>] [-f|--prompt-file <path>] [prompt...]`

Open a 3-pane tmux layout in the current window: AI tool in the top-left (70% tall, focused), bash in the bottom-left (30% tall), and `nvim` (LazyVim) on the right (full height, 70% wide). The Neovim pane opens on the project dir and drops straight into the LazyGit view (same as `<leader>gg` / the `nvg` alias); quitting LazyGit leaves you in the project explorer. Must be run from inside tmux. `tav` is a wrapper over `dot wt layout`, which refuses to lay out a pane an agent is running in (it would end that agent).

The AI pane is **respawned** with a non-interactive launcher (the harness shortcuts `cl`, `cca`, `gr`, `gra`, `oc`, `oca`, `ag`, `aga`, `to`, `toa` expanded from the `dot` CLI's own table, since the launcher runs outside an interactive shell; pending DA/OSC replies drained). Grok is started under `bin/tty-filter-da`, which drops Device Attributes / cursor-position replies (`0;2600;1c`, `84;0;0c`) before they reach the TUI — those keystrokes dismiss Grok’s welcome card permanently (not a session resume) and `C-u` can only clear the leftover prompt text. Neovim (and k9s in `tavk`) start ~2.5s later. For Grok only, a prompt scrub polls briefly and `C-u`s any DA body that slips through (in another harness, `C-u` would wipe text you typed). When the AI tool exits, that pane drops into a normal interactive `$SHELL`. The AI pane is tagged with tmux pane options for `dot wt` and `dot agent`: `@ai_tool` (`claude`, `grok`, `opencode`, `agy`, `topsoil`), `@ai_wt` (the worktree root), and `@ai_state` / `@ai_state_at` (`starting`, then whatever the hooks in `ai/hooks/session_state.sh` report; `exited` once the AI tool returns). Claude Code sessions get `--name <project>/<branch or folder>` so other sessions can address them, and Claude, Grok, and Antigravity get the model and effort that [`wtc`](#agent-sessions) saved for the worktree. The current dir is pre-trusted for Grok, Claude Code, and Antigravity (same grants `wta`/`wtc` write), so none stops on a trust prompt.

Bare positional arguments are the **initial prompt** — the AI tool launches straight into it (joined into a single argument, so quoting is optional; OpenCode gets it as `--prompt=` since its positional argument is a directory, and Antigravity gets `-i`). Topsoil's TUI does not take an initial prompt yet: `tav` and `wtc` warn and open the session without it. `-f`/`--prompt-file` reads the prompt from a file and leaves the file alone. The prompt reaches the agent through a private temp file that the launcher reads once and deletes, so any size and any quoting arrive intact. The tool defaults to the project's harness (`dot project harness`) when one is set, else `$AI_TOOL` (set from the profile's `ai.default` or via `dot ai tool`; `tav` errors when it is unset); use `-t`/`--tool` to override it for one call. The override accepts a full command including flags (e.g. `-t "gra -c"`). Use `--` before a prompt that begins with a dash.

```bash
tav                            # just the layout, uses the project harness or $AI_TOOL
tav "add a contact me page"    # launch that harness with a prompt
tav -t "gra -c" "fix the bug"  # resume Grok, with a prompt
tav -t oc "make it blue"       # override the AI tool for this call
tav -f /tmp/handoff.md         # initial prompt from a file
```

---

### `tavk [-t|--tool <ai-cmd>] [-f|--prompt-file <path>] [prompt...]`

Same as [`tav`](#tav--t--tool-ai-cmd--f--prompt-file-path-prompt) but with a 4th pane: bottom-right (30% tall, 70% wide) runs `k9s`. Takes the same `-t`/`--tool` / `-f`/`--prompt-file` flags and prompt arguments.

```bash
tavk                            # 4-pane variant with k9s in the bottom-right
tavk "fix the k8s deploy"       # 4-pane variant with an initial prompt
tavk -t "gra -c" "..."          # 4-pane variant resuming Grok
tavk -f /tmp/handoff.md         # 4-pane variant with a file-based prompt
```

---

### `ts` \*

Unified tmux session picker with fzf preview. One picker, three actions via keybinds:

- **`ENTER`** — switch to the highlighted session (switches client inside tmux, attaches otherwise)
- **`Ctrl-X`** — kill selected sessions (use `TAB` to multi-select). If your current attached session is among them, the client is auto-switched to a surviving session first so you're never detached. If the current session is the *only* one left, it's skipped with a warning.
- **`Ctrl-R`** — rename the highlighted session (prompts for the new name)

```bash
ts    # picker — pick an action with ENTER / Ctrl-X / Ctrl-R
```

---

### `tp` \*

Pick a project under `~/projects` (or `~/Projects` when that's the one that exists) with fzf and land in a tmux session named after it, in that project's folder. `~/.dotfiles` is listed too, sorted in as `dotfiles` (the session's name); a `dotfiles` session that `dot wt` already opened in that folder is reused, not doubled. Use it instead of `tmux` in a fresh terminal: it starts the server if none is running, attaches to the project's session if one is already open, and switches the client when run inside tmux. Same picker as `prefix` + `C`. When it creates the session for a worktree project (bare repo at the root), it also opens a window for each worktree, like [`wtaa`](#wtaa), so after a reboot one pick brings the whole project back. A new session for a project without a sandbox config first asks once whether to set one up ([`dot sb offer`](sandbox.md#asking-on-a-new-session)): yes builds the sandbox, no is remembered.

```bash
tp    # pick a project, then you're in its session
```

---

### `tw` \*

Switch to any tmux window across **all** sessions with fzf and a live preview of the highlighted window's active pane. Useful after `dot wt open --all` restores 10+ windows and you want to jump straight to one without first picking a session.

```bash
tw    # fzf picker over every window in every session
```

---

## Agent sessions

One agent session per git worktree, each in its own tmux window with the `tav` layout. The tmux layout keeps worktrees beside a bare repository (`<project>/.git`, set up by [`gcb`](#gcb-repo-url)). A plain clone, which is what Grok Build and OpenCode Desktop open, gets the same codename folder in `<repo>.worktrees` next to the clone, and `dot wt new --no-window` prints that path without a tmux window. Every new session gets a generated two-word name (`brisk-otter`), and the window shows the branch checked out there. `wtc`, `wta`, `wtx`, `tav` and `tavk` are thin wrappers over `dot wt` (`dot wt --help` lists its commands; `dot agent` sends messages, labels windows and handles claims).

### `wtc [-p|--prompt <text>] [-n|--no-switch] [-j|--job <job>] [-m|--model <model>] [-e|--effort <level>] [branch [base]]`

Start a session. `dot wt new` fetches `origin` (20-second limit; set `DOT_NO_FETCH=1` to skip), fast-forwards the local default branch to `origin`'s (a local branch that has diverged from `origin` is left alone with a warning, and the session starts from `origin`'s), makes a new codename folder, links the project's agent files there (`dot project link`), and opens its window. **By default it then jumps to that window.**

- **No branch:** the folder starts on a detached HEAD at the latest default branch. Talk to the agent; once the work is clear it names the branch in place (`git switch -c fix/142-retry-backoff`) before its first commit, and the window label follows. The folder name never changes.
- **A branch:** a new one is created from `base` (default: the latest default branch) without upstream tracking; an existing local branch is fast-forwarded to `origin` if it is strictly behind; a branch only on `origin` gets a tracking branch. A branch that is already checked out in a folder just opens that folder's window.

Pass `-p`/`--prompt` (or `-f`/`--prompt-file`) to start the agent on a prompt. Pass `-n`/`--no-switch` to stay on the current window; agents spawn this way so focus is not stolen. Run without `-n` from a plain shell at the project root that is the only window in its tmux session, `wtc` builds the session in that window instead of opening a second one. A window that `wtx` is still closing in the background does not count, so `wtc` right after `wtx` reuses the spare shell. Other windows are built from outside (created detached, split, agent started), and per-directory trust prompts are pre-accepted (Grok: `--trust` and a grant for the folder; Claude Code: `hasTrustDialogAccepted` in `~/.claude.json`; Antigravity: `trustedWorkspaces` in `~/.gemini/antigravity-cli/settings.json`), so an unattended agent starts without anyone pressing **y**.

Pass `-j`/`--job` to use a job's model and effort from `ai/models.yaml` (`plan`, `implement`, `review`, `small`) for the harness that launch uses (the project's, else `$AI_TOOL`); `-m`/`--model` and `-e`/`--effort` override it. The choice is saved in the worktree's git directory (`ai-launch`), so every later launch there (`wta`, `tav`, a continued conversation) keeps it. OpenCode has no per-session flag and starts on its configured default; Antigravity passes only `--effort` from `-j` (its job entries hold subagent tiers, not `agy --model` names). A job spawn refuses the default branch itself.

A bare project and a plain clone both work. The tmux wrappers need a terminal running tmux; a desktop session uses `dot wt new --no-window` and does the work in the printed folder. Requires `$AI_TOOL` / `$AI_TOOL_RESUME` — run `dot ai tool` first.

```bash
wtc                                         # detached session on the latest default branch, jump to it
wtc feature/auth -p "add a contact page"    # new branch, start the agent on a prompt
wtc hotfix/login production                 # new branch off an explicit base
wtc -n -j implement -f /tmp/handoff.md fix/retry   # agent-style spawn, focus stays put
```

---

### `wta [-p|--prompt <text>] [branch|folder]` \*

Go back to a session: open its window, or switch to it if it is open. Takes a branch or a folder name; with none, the only worktree, or an fzf picker showing branch and folder. The target tmux session is the one you are in when your pane sits inside the project, else one named after the project. A reopened session continues its conversation: Grok is pinned with `-r <session-id>` and OpenCode with `-s <session-id>` (each picks the newest root session in that worktree with real messages, not an empty one), and Claude Code and Antigravity resume with `-c` when they have history for that folder. `wta`, `wtc`, `tav` and `tavk` launch every harness without permission prompts (`cca`, `gra`, `oca`, `aga`, `toa`); the plain `cl`, `gr`, `oc`, `ag`, `to` aliases still prompt when you type them. When your window is a lone empty shell at the project root (the only window in its session), `wta` takes it over instead of opening a second window, like `wtc`. `wta` is a wrapper over `dot wt open --switch`.

```bash
wta                          # picker (or the only worktree)
wta feature/auth             # by branch
wta brisk-otter -p "rebase onto main and rerun the tests"   # by folder, with a prompt
```

---

### `wtaa`

Open a window for every worktree in the project, continuing each conversation the same way `wta` does, and switch to the first. Worktrees that already have a window are left alone. A worktree whose folder is gone is skipped too: tmux would otherwise open that window in the home directory. `git worktree prune` drops it. Use `wtaa` to restore a project after a reboot. `wtaa` is a wrapper over `dot wt open --all --switch`.

---

### `wtx [-y] [--park|--discard|--merged] [branch|folder...]` \*

Close sessions. In a session folder inside tmux, with no names, it runs `dot wt close --here` (with any flags). Otherwise it passes its arguments to `dot wt close`: names close those worktrees, and none opens the fzf picker. See `dot wt close --help`.

Closing deletes the worktree's branch, and also any other branch it had checked out earlier (an agent may open a second one for a separate change), as long as that branch's work lives elsewhere and no other worktree has it. The last line of output, also in the close log, names each branch deleted or kept, and why.

```bash
wtx                 # close this session after a y/N prompt (its work is merged, in another branch, or pushed)
wtx -y              # same, without the prompt
wtx --park          # push this branch to origin, then close; wtc <branch> brings it back
wtx --discard       # close and drop commits that exist nowhere else (asks first)
```

---

## Dotfiles

### `dot self aliases [query]` \*

Interactive fzf explorer for all shell functions and aliases defined in `functions.d/` and `.aliases`. A `dot` subcommand (`cli/src/dotcli/aliases.py`), not a standalone shell function. Shows type, name, category, and description in the list; the preview pane shows the full function body or alias expansion.

```bash
dot self aliases          # Browse everything interactively
dot self aliases kube     # Pre-filter to Kubernetes shortcuts
```

**Controls:**
- Type to fuzzy-search across name, category, description, and alias command
- `ENTER` — copy the selected name to the clipboard (printed when no clipboard tool is found)
- `Ctrl-H` — toggle the preview pane

---

## Tab completion

Many of these commands tab-complete their arguments from a live source. Completions live in `completions.d/*.sh` (one topic fragment per file, mirroring `functions.d/`), written once in bash style and shared with zsh via `bashcompinit`.

| Command(s) | Completes |
|---|---|
| `cdr` | directories relative to the git repo root |
| `kc` | kubectl context names |
| `kn` `ktns` `kdp` `kdd` `kdelp` `ks` | namespaces (current context) |
| `kcs` | kubeconfig files in `~/.kube` |
| `kl` `ke` | namespace → pod → container (positional) |
| `k9` | `-c` contexts, `-n` namespaces (+ `all`, scoped to `-c`) |
| `eksc` `ssm` `ssmpf` `ssmpfh` `ssmrun` | `-p` AWS profiles, `-r` regions |
| `ta` `tk` | tmux session names |
| `frk` `fkr` `fks` | Flux Kustomization names |
| `frh` | Flux HelmRelease names |
| `wta` `wtx` `wtr` | worktree branch and folder names |
| `dot` | subcommands and options; `dot self install <item>`; `dot self profile use <name>` (cached click completion, regenerated by `dot self update`) |

Notes:
- Remote sources are bounded (`--request-timeout=2s`) and fail silent — if the cluster is unreachable, completion just returns nothing and the function's fzf fallback still works.
- Slow AWS API lookups (SSM instance IDs, EKS cluster names) are intentionally **not** completed; use the function's fzf picker instead.
- Alias completions (`ta` `tk` `frk` `fkr` `fks` `frh`) are bash-only. On zsh the alias expands first, so the underlying tool's native completion (e.g. `_tmux`, `flux`) takes over.

---

## Notes

- Functions marked with \* use fzf for interactive selection
- Most Kubernetes functions respect the current namespace context
- Many functions provide both interactive (fzf) and direct argument modes
- `wtc` in tmux works on a bare clone (`gcb`) or a plain clone; without tmux use `dot wt new --no-window`. `dot project where` says which layout a folder is in
- `wtc` / `wta` create tmux sessions — use `tl` to list and `tka` to kill all
