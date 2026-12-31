# Shell Aliases Reference

This document provides a reference for all custom shell aliases available in this dotfiles repository.

## File System

### ls Variations

- `la` - List all files in long format with human-readable sizes (`ls -lAh`)
- `ll` - List all files including hidden in long format (`ls -lah`)

### Directory Navigation

- `up` - Go up one directory (`cd ..`)
- `up2` - Go up two directories (`cd ../..`)
- `up3` - Go up three directories (`cd ../../..`)
- `up4` - Go up four directories (`cd ../../../..`)

---

## General Commands

- `g` - Git shortcut (`git`)
- `diff` - Enable colored diff output (`diff --color=auto`)
- `grep` - Enable colored grep output (`grep --color=auto`)
- `mkdir` - Create directories with verbose parent creation (`mkdir -pv`)

---

## Neovim

- `v`, `nv` - Launch Neovim (`nvim`)
- `vim` - Redirect `vim` to Neovim
- `nvg` - Launch Neovim straight into the LazyGit view (same as `<leader>gg`, via `Snacks.lazygit()`)

---

## Dropbox

- `db` - Dropbox CLI (`dropbox-cli`)

---

## Kubernetes

Basic kubectl shortcuts and resource viewing. See [functions.md](functions.md) for interactive fzf-enabled functions.

### Core

- `k` - kubectl shortcut
- `kapi` - List API resources (`kubectl api-resources`)
- `kcg` - Get contexts (`kubectl config get-contexts`)

### Deployments

- `kd` - Get deployments (`kubectl get deployments`)
- `kda` - Get deployments in all namespaces

### Events

- `kev` - Get events sorted by timestamp (`kubectl get events --sort-by='.lastTimestamp'`)
- `keva` - Get events in all namespaces sorted by timestamp

### Namespaces

- `kns` - Get namespaces (`kubectl get namespaces`)
- `knsw` - Watch namespaces (`kubectl get namespaces --watch`)

### Pods

- `kp` - Get pods (`kubectl get pods`)
- `kpad` - Get pods in all namespaces with detailed output (`-o wide`)
- `kpaw` - Watch pods in all namespaces
- `kpd` - Get pods with detailed output (`-o wide`)
- `kpw` - Watch pods

### ReplicaSets

- `krs` - Get replicasets (`kubectl get replicasets`)
- `krsa` - Get replicasets in all namespaces

### Secrets

- `kse` - Get secrets (`kubectl get secrets`)
- `ksea` - Get secrets in all namespaces

### StatefulSets

- `kss` - Get statefulsets (`kubectl get statefulsets`)
- `kssa` - Get statefulsets in all namespaces

### Services

- `ksv` - Get services (`kubectl get services`)
- `ksva` - Get services in all namespaces

---

## Flux CD

GitOps toolkit shortcuts for managing Flux resources.

### Events & Monitoring

- `fe` - Get Flux events (`flux events`)
- `fea` - Get Flux events in all namespaces
- `fs` - Show Flux statistics (`flux stats`)
- `fkw` - Watch kustomizations in all namespaces (`watch -n 1 flux get kustomizations --all-namespaces`)

### Sources

- `fgs` - Get git sources (`flux get sources git`)

### Kustomizations

- `fkls` - List kustomizations in all namespaces (`flux get kustomizations --all-namespaces`)
- `fkr` - Resume kustomization (`flux resume kustomization`)
- `fks` - Suspend kustomization (`flux suspend kustomization`)

### Reconciliation

- `frg` - Reconcile flux-system git source (`flux reconcile source git flux-system`)
- `frh` - Reconcile helmrelease with source (`flux reconcile helmrelease --with-source`)
- `frk` - Reconcile kustomization with source (`flux reconcile kustomization --with-source`)
- `fro` - Reconcile flux-system OCI source (`flux reconcile source oci flux-system`)

---

## AWS

- `assume` - Granted: assume AWS profile and export creds into shell (`source assume`)
- `ssmls` - List SSM-managed instances (id, name, platform, IP)

See [functions.md](functions.md) for SSM session and port-forward functions (`ssm`, `ssmpf`, `ssmpfh`, `ssmrun`).

---

## Terraform

- `tf` - Terraform command shortcut

---

## Docker

- `d` - Docker command shortcut
- `dc` - Docker Compose shortcut (`docker compose`)

---

## Netcat

Port connectivity checks. `nc` flags differ between BSD (macOS) and GNU/ncat builds, but `-z`, `-v`, `-u`, and `-w` are portable across all three.

- `ncz` - Quick TCP port check, verbose (`nc -zv`) — e.g. `ncz host 443`
- `ncscan` - TCP port scan with 1s timeout, supports ranges (`nc -zv -w 1`) — e.g. `ncscan host 20-25`
- `ncudp` - Quick UDP port check, verbose (`nc -zvu`)

---

## NetBird

NetBird VPN client (`netbird`).

- `nb` - NetBird CLI (`netbird`)
- `nbs` - Connection status summary (`netbird status`)
- `nbsd` - Detailed status with every peer (`netbird status -d`)
- `nbu` - Connect (`netbird up`)
- `nbd` - Disconnect (`netbird down`)
- `nbr` - Reconnect (`netbird down && netbird up`) — e.g. when the personal Gitea times out
- `nbn` - List networks and routes (`netbird networks list`)

---

## DNS

DNS resolution lookups.

- `nsl` - DNS lookup via `nslookup` — e.g. `nsl example.com`

---

## Skaffold

Kubernetes development workflow tool shortcuts.

- `skd` - Skaffold dev mode (`skaffold dev`)
- `skdel` - Skaffold delete (`skaffold delete`)
- `skdelm` - Skaffold delete module (`skaffold delete --module`)
- `skdp` - Skaffold dev with profile (`skaffold dev --profile`)
- `skr` - Skaffold run (`skaffold run`)
- `skrm` - Skaffold run module (`skaffold run --module`)
- `skrp` - Skaffold run with profile (`skaffold run --profile`)

---

## Tmux

- `ta` - Attach to a named session (`tmux attach -t`)
- `tl` - List all sessions (`tmux ls`)
- `tn` - Create a new named session (`tmux new -s`)
- `tk` - Kill a named session (`tmux kill-session -t`)
- `tka` - Kill the tmux server and all sessions (`tmux kill-server`)

---

## Worktree sessions

Shortcuts for `dot wt` across a project's worktrees; `wtc`, `wta`, `wtaa` and `wtx` are functions, see [functions.md](functions.md).

- `wte <cmd> [args...]` - Run a command in every worktree (`dot wt each --`), e.g. `wte git status -s`
- `wtr [<name>...]` - Rebase this worktree, or the named ones, onto the default branch (`dot wt rebase`)
- `wtra` - Rebase every worktree onto the default branch (`dot wt rebase --all`)
- `wtran` - Same, and message each moved worktree's agent session (`dot wt rebase --all --notify`)

---

## Sandboxes

Shortcuts for `dot sb` in the current project; see [sandbox.md](sandbox.md).

- `sbu` - Create or start the project's sandbox (`dot sb up`)
- `sba [<harness>] [-- args...]` - Run an agent harness in the sandbox, in this folder (`dot sb agent`)
- `sbs` - Open a shell in the sandbox, in this folder (`dot sb sh`)
- `sbr` - Stop and start the sandbox (`dot sb restart`)

---

## OpenCode

- `oc` - OpenCode CLI (`opencode`)
- `oca` - OpenCode TUI with auto-approve (`opencode --auto`)

---

## Claude Code

- `cl` - Claude Code CLI (`claude`)
- `cca` - Claude Code with permission prompts skipped (`claude --permission-mode bypassPermissions`)

---

## Grok

- `gr` - Grok Build TUI (`grok --trust`; auto-trusts the cwd)
- `gra` - Grok Build TUI with auto-approve (`grok --always-approve --trust`)

---

## Antigravity

- `ag` - Antigravity CLI (`agy`)
- `aga` - Antigravity CLI with permission prompts skipped (`agy --dangerously-skip-permissions`)

---

## Topsoil

- `to` - Topsoil CLI (`topsoil`)
- `toa` - Topsoil CLI with permission prompts skipped (`topsoil --permission-mode bypass`)

---

## Ollama

- `ol` - Ollama CLI (`ollama`)
- `ols` - List installed Ollama models (`ollama list`)
- `olp` - Pull an Ollama model (`ollama pull`)

---

## Starship

- `stk` - Toggle Kubernetes module in prompt (`starship toggle kubernetes`)
- `sta` - Toggle AWS module in prompt (`starship toggle aws`)
- `stj` - Toggle Jobs module in prompt (`starship toggle jobs`)
- `stn` - Toggle Node.js module in prompt (`starship toggle nodejs`)
- `stt` - Toggle Terraform module in prompt (`starship toggle terraform`)
- `stp` - Toggle Python module in prompt (`starship toggle python`)

---

## Dotfiles

- `dot self aliases [query]` — Interactive fzf explorer for all functions and aliases — see [functions.md](functions.md#dotfiles)

---

## Notes

- Many Kubernetes operations have interactive fzf-enabled functions available — see [functions.md](functions.md)
- Aliases prefixed with `k` are Kubernetes-related
- Aliases prefixed with `f` are Flux CD-related
- Most aliases support standard command arguments after the alias
