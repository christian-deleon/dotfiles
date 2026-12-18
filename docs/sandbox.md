# Sandboxes

`dot sb` runs a project's agents in a [Docker Sandbox](https://docs.docker.com/ai/sandboxes/) (`sbx`): a microVM with its own kernel and Docker, the project mounted at the same path, and a network proxy that lets through only the hosts its config allows. One sandbox serves a whole project, every worktree included. Your editor and shell panes stay on the host.

The agents see the project folder and a read-only export of the dotfiles and agent-files, nothing else of yours: no `~/.ssh`, no `~/.config`, none of your 1Password vaults. They commit as a bot account and cannot merge. `.git/config`, `.git/hooks` and the claims folder are read-only inside.

Inside, `~/.dotfiles` is a real clone at the host's commit with the `sandbox` profile installed, so a shell in the sandbox (`dot sb sh`) has your shell config, the `dot` CLI and your tools (see [Inside a sandbox](#inside-a-sandbox)).

The commands are in `dot sb --help`; this page covers what help does not.

## Config

sbx merges three environment files, in this order; later values win, mappings merge by key, most lists add up:

| File | Whose | Holds |
|---|---|---|
| `sbx/defaults.sbxenv.yaml` | the dotfiles, public | The mounts, the bridge port, the dotfiles and OpenCode kits, Docker's Claude, Grok and Antigravity kits |
| `agent-files/sandbox/defaults.sbxenv.yaml` | yours, private, optional | What every sandbox of yours shares: the bot identity, its signing key, the forge and model secrets |
| `agent-files/projects/<name>/sandbox/sbxenv.yaml` and `kit/` | the project's, private | Memory, CPUs, disk, env, the project's kit (tools, hosts, credentials), its secrets and bindings |

Without the third file a project has no sandbox. `dot sb init` writes it from `sbx/template/` and commits it in agent-files; pushing stays manual (but see [Asking on a new session](#asking-on-a-new-session)). The config never lives in the project repo, so an agent cannot widen its own sandbox. Changes to kits, mounts, secrets or options apply with `dot sb rebuild`. The [environment file format](https://docs.docker.com/ai/sandboxes/configuration/environment-files/) and the [kit spec](https://docs.docker.com/ai/sandboxes/kits/) list every field.

dot reads values of its own from the files' `args` defaults: `disk`, the size of the sandbox's Docker disk (fixed at creation); `opAccount`, the agents' 1Password service account (see [Secrets](#secrets)); `signingKey`, a 1Password reference to the bot's SSH private key; `netbirdSetupKey`, the setup key the [NetBird kit](#netbird) joins with; and `secretEnv-<NAME>`, a reference whose value every session gets as `NAME` (see [Secrets](#secrets)). There are no tiers: a sandbox reaches only the hosts its kits allow, unless the project lists the `open` kit (commented out in the template), which allows any host but cloud metadata.

Your private defaults look roughly like this (the forge part only for a self-hosted Gitea; `<dotfiles>` is the absolute path of `~/.dotfiles`):

```yaml
schemaVersion: "1"
args:
  opAccount:
    default: personal
  signingKey:
    default: op://Agents/bot-signing-key/private key
env:
  DOT_BOT_NAME: agent bot
  DOT_BOT_EMAIL: agent-bot@example.com
kits:
  - source: docker.io/sbx/gitea
    args: {host: git.example.com}
  - source: <dotfiles>/sbx/kits/forge
    args: {forge: git.example.com}
secrets:
  gitea:
    command: <dotfiles>/bin/dot sb secret --account personal op://Agents/bot-gitea-token/credential
  bedrock:
    command: <dotfiles>/bin/dot sb secret --account personal op://Agents/bedrock/credential
```

## Inside a sandbox

dot's export (`$XDG_STATE_HOME/dotfiles/sb/export/current`, mounted read-only) holds the production checkout's HEAD as files and as a git bundle, the private agent-files at their HEAD, and the harness homes rendered from them. When a sandbox is created, the dotfiles kit:

1. installs a C compiler, for Neovim's treesitter parsers;
2. clones the bundle into `~/.dotfiles`, on the host's branch and commit, with `origin` set to the GitHub URL;
3. runs `~/.dotfiles/install.sh --profile sandbox` (`profiles/sandbox.yaml`): the shell config sourced from `~/.bashrc`, the `dot` CLI and the tools;
4. installs Neovim's plugins and parsers, while the install allow list still reaches GitHub, and puts back the committed `lazy-lock.json`.

A failed tool leaves the sandbox usable: the install's log is `~/.cache/dot-sb/install.log`, and `~/.dotfiles/install.sh --profile sandbox` runs again inside. GitHub, PyPI and the release hosts are open only while the kits install, so the clone does not update itself: `dot sb rebuild` makes a new one at the host's current commit. `DOT_AGENT_FILES` points every session at the export's agent-files. The harness homes still come from the export, placed by `sbx/guest/launch` when a session starts.

`~/.local/bin/dot` is the real CLI. The commands the bridge allows (below) still run on the host: inside a sandbox, where `DOT_BRIDGE` is set, dot hands them to `sbx/guest/dot`, which sends them to the bridge. Everything else runs in the sandbox.

## Secrets

By default the sandbox holds no credential: the sbx proxy injects it on the way out, and the agents see a placeholder. Each `secrets:` entry's `command:` runs on the host, as you, from sbx's daemon without your environment, so it must not prompt. `dot sb secret --account <name> <op://…>` is that command: it reads 1Password with an agents' service account, whose token sits in `~/.config/op/agent-service-accounts/<name>` (mode 600). Each account reads only its agents' vault; your personal token and the desktop app are never used, so a sandbox secret cannot reach your own vaults. Nothing comes from `~/.localrc`.

The `opAccount` arg names a sandbox's service account: set your default in your private defaults, and a project whose secrets live in another 1Password account (a client's, say) sets its own. dot reads the signing key, the NetBird key and the session secrets with it, and every session gets its token as `OP_SERVICE_ACCOUNT_TOKEN`, so `op` works inside without a prompt. An agent can then read everything in that vault: keep only agent-grade secrets there.

A credential the proxy cannot inject goes in a `secretEnv-<NAME>` arg instead: a token for a host reached through NetBird, anything the client signs or decrypts with itself. dot reads it with the sandbox's service account each time a session starts and writes it, with the bridge token, to the session's env file on the host (mode 600), so every process in that session sees the real value. Keep such secrets in the agents' vault and scoped to what an agent may do. One that cannot be read is left out with a warning.

```yaml
args:
  secretEnv-NPM_TOKEN:
    default: op://Agents/npm-token/credential
```

## NetBird

The `netbird` kit makes the sandbox its own NetBird peer, so NetBird's access policies decide which private hosts the agents reach, as their own group rather than through your machine's peer. NetBird is a split tunnel: traffic to NetBird addresses and names goes through the sandbox's tunnel and skips the proxy and its allow lists; everything else still goes through the proxy. sbx carries no UDP, so the peer connects through NetBird's relay over TCP.

A kit cannot carry a real secret into the sandbox, and the key is needed at boot, so `dot sb up` writes the `netbirdSetupKey` reference's value to `/etc/netbird-sbx/setup-key` the first time and runs the kit's join script; every boot after that joins on its own. Use an ephemeral, reusable key that puts the peer in a group for sandboxes: NetBird drops a stopped sandbox's peer after a while, and the next boot enrolls again with the same key. The join script takes over `/etc/resolv.conf`, which sbx mounts read-only, so NetBird's DNS answers for the network's names and passes the rest on.

A forge on NetBird is out of the proxy's reach, so Docker's `gitea` kit cannot inject its token. Give sessions the bot's token as `GITEA_TOKEN`, which the `forge` kit's git credential helper and `gt` use, name the forge in `GITEA_CLI_HOST` for `gt`, and keep the host off the proxy. The bot's key only signs commits, so the forge kit sends SSH remotes over HTTPS:

```yaml
args:
  netbirdSetupKey:
    default: op://Agents/netbird-setup-key/credential
  secretEnv-GITEA_TOKEN:
    default: op://Agents/bot-gitea-token/credential
env:
  GITEA_CLI_HOST: https://git.example.com
  NO_PROXY: localhost,127.0.0.1,::1,gateway.docker.internal,git.example.com
  no_proxy: localhost,127.0.0.1,::1,gateway.docker.internal,git.example.com
kits:
  - source: <dotfiles>/sbx/kits/netbird
    args: {management: netbird.example.com}
  - source: <dotfiles>/sbx/kits/forge
    args: {forge: git.example.com}
```

The forge kit's deny rule for the merge API is a proxy rule too, so on NetBird only the forge's own branch protection keeps the bot from merging.

## The bridge

Inside the sandbox, `tmux` and the bridge's `dot` commands go through shims that call `dot sb bridge serve` on the host (`127.0.0.1:47787`, a systemd user unit or a LaunchAgent). Each sandbox has its own token, and the bridge runs only:

- the tmux forms the agent hooks use, on the caller's own pane (the status dots and window names keep working);
- `dot agent claim`, `title`, `header`, and `send` to sessions in the same sandbox;
- `dot project profile|default|dir` (`default --refresh` fetches origin) and `dot wt ls --json`, for the sandbox's project.

Everything else is refused with exit 77, and so is a request from a folder whose git links lead anywhere but the project's own `.git`. `dot sb up` starts the bridge when it is down, and restarts it when it still runs code an update has since changed; `dot self update` does the same.

## Asking on a new session

When the project picker (prefix+C, `tp`) opens a new session for a project with no sandbox config, it runs `dot sb offer`, which asks once whether to set one up. Yes writes the starter config, commits and pushes agent-files, and builds the sandbox (`dot sb up -y`). The session itself opens on the host in the project folder; agents in worktrees (`wtc`, `wta`) run in the sandbox. Edit the config afterwards and `dot sb rebuild`. No writes `agent-files/projects/<name>/sandbox/declined`, committed and pushed, so no machine asks again; `dot sb init` still sets one up and drops the file. It asks only in a terminal with `sbx` installed. A failed push leaves the commit local with a warning.

## Turning sandboxes off

`dot sb disable` keeps one project's agents on the host for good: it removes the sandbox and the project's config from agent-files, records a no (the same `declined` file the offer writes), and commits and pushes, so no machine uses or offers a sandbox for it. `dot sb init` sets one up again. Without `-y` it asks first, since the sandbox's disk is lost.

`dot sb disable --all` is the switch for every project: it writes `agent-files/sandbox/disabled`, pushed, and from then on worktree agents run on the host and no new session offers a sandbox. Configs and running sandboxes stay (stop them with `dot sb rm`), and `dot sb up` and `dot sb agent` still work by hand. `dot sb enable` removes the file; projects with a config use their sandbox again.

## Worktree windows

In a project with a sandbox config, `dot wt new`, `open` and `layout` (and `wtc`, `wta`) start its agents in the sandbox, creating the sandbox first when it does not exist yet, also after `dot sb rm`. `--no-sandbox` keeps a worktree's agents on the host until `--sandbox`. dot decides from its own state on the host, never from the worktree or its git files, which the sandbox can write: it records the project's root the first time it sees the project, and from then on goes by that folder.

## One-time setup

These change live systems, so they are yours to do:

1. **Network policy.** The sandboxes' allow lists mean nothing while sbx's global policy allows everything; `dot self doctor` and `dot sb up` warn until it denies. Switching stops every running sandbox and wipes the global rules: `sbx policy reset --force`, then `sbx policy init deny-all`.
2. **Bot account.** A forge user for the agents with write access to the repositories they work on, a token scoped to repositories and issues, and no direct pushes or merges on default branches. Make an SSH key for it and register the public half as its signing key.
3. **1Password.** A vault for the agents with the bot's token and signing key (and the Bedrock key), a service account that reads only that vault, and its token in `~/.config/op/agent-service-accounts/<name>`, mode 600; one per 1Password account whose projects get sandboxes.
4. **NetBird (optional).** A group for sandboxes, an access policy from it to each private host agents may reach, and an ephemeral, reusable setup key that assigns the group, stored in the agents' vault.
5. **Private defaults.** Write `agent-files/sandbox/defaults.sbxenv.yaml` as sketched above.
6. **Bridge service.** Once this lands, `dot self install sbx` installs sbx and the bridge's service.

## Limits

- The worktree is shared, `.git` included. Tools you run on the host in a sandboxed worktree trust files the agent wrote: LazyGit and git in Neovim, `just` recipes, test runs, scripts, and git itself, which runs hooks, filters and drivers its config names. dot's own git calls ignore those settings and refuse a worktree whose git links were redirected; nothing else does. When dot refuses one, run no git inside it: `git -C <project> worktree repair <worktree>` from the project restores the links.
- `git push -u` cannot record the upstream, since `.git/config` is read-only; name the branch on each push.
