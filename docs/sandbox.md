# Sandboxed agent sessions

`wto` can run a project's agent sessions inside a [Docker Sandbox](https://docs.docker.com/ai/sandboxes/) (`sbx`): a microVM with its own kernel, its own Docker engine and a network proxy that allows only the hosts you list. One sandbox serves a whole project. Every worktree window of that project runs its agent there, with Claude Code, Grok, OpenCode and Antigravity side by side, while your editor and shell panes stay on the host.

The agents see the project's folder and nothing else of yours: no `~/.ssh`, no `~/.config`, no `~/.dotfiles`, no 1Password. They commit and push as a bot account and cannot merge.

## Turning it on

A project opts in with one line in its profile (`.agents/profile.md`, the file `/onboard` writes):

```markdown
- Sandbox: project; memory 12g; disk 300g
```

| Part | Meaning |
|---|---|
| `locked` | Model APIs and your forge only. |
| `project` | `locked` plus the hosts the project's kit lists. |
| `open` | Any host, except the cloud metadata address and `WTO_SANDBOX_DENY`. |
| `off` | Same as no line. |
| `memory 12g` | VM memory cap (default `8g`). Builds fill the VM's page cache, which the host cannot take back, so cap it. |
| `disk 300g` | Size of the sandbox's Docker disk (default `64g`). |
| `name x` | Sandbox name (default: the project folder's name). Two projects with the same name share one sandbox; the first one's settings win. |

wto reads that line, and the project's kit, from the **default branch on origin**, never from the worktree: an agent inside the sandbox can edit the worktree, and must not be able to widen its own sandbox. A change takes effect once merged, with `wto sandbox recreate`.

One window can go either way regardless of the line: `wtc --sandbox …` / `wta --no-sandbox <name>` (`wto new` / `wto open`). The choice is kept for that worktree until you flip it again.

## What a kit is

A kit is a folder with a `kit.yaml` that sbx layers onto a sandbox when it makes it. It can install tools, allow or deny network hosts, add instructions for the agents, and run steps each time the sandbox starts. It cannot mount host files or read your credentials. Every sandbox wto makes gets these kits, in this order:

| Kit | Where | Does |
|---|---|---|
| Dotfiles | `sbx/kits/dotfiles` | Shims for `tmux` and `wto` that reach the host bridge; house rules for the agents. |
| Claude, Grok, Antigravity | Docker's `claude-mixin`, `grok-mixin`, `antigravity-mixin` | The harnesses and their model API hosts. |
| OpenCode | `sbx/kits/opencode` | OpenCode on Bedrock. |
| Gitea + forge rules | Docker's `gitea`, `sbx/kits/forge` | The bot's token on your forge, no merges through its API, commit signing with the bot's key. Only when origin is not GitHub, GitLab or Bitbucket. |
| The project's kit | `.agents/sandbox/` in the project | What the project needs: build tools, package registries. Not in `locked`. |
| Open tier | `sbx/kits/open` | Allow everything but the metadata address. Only in `open`. |

`wto sandbox init` writes a commented starter kit into the current worktree's `.agents/sandbox/`: a `kit.yaml` and a `secrets` file. Edit, commit and merge them like any other change; `sbx kit inspect .agents/sandbox` checks the YAML. The [kit spec](https://docs.docker.com/ai/sandboxes/kits/) lists every capability.

`.agents/sandbox/secrets` lists credentials the sandbox proxy holds for the project (the agents only see placeholders):

```text
registry <host> <username> <command that prints the password>
custom <ENV_VAR> <host> <command that prints the value>
```

Each command runs **on your machine, as you**. Registry logins are renewed every six hours; custom ones whenever the proxy needs them. Name no file inside the project in them, since the sandbox can rewrite those.

## How the harnesses get their config

wto exports the dotfiles' tracked files (no submodules, no generated MCP configs, which carry tokens) to a read-only folder and mounts it. The first launch after a change installs each harness's rules, skills, agents and hooks from it, as `dot update` would. MCP servers are not installed in the sandbox.

Log in to each harness once per sandbox (`/login` in Claude Code, and so on); the login lasts until `wto sandbox recreate`.

## Commands

| Command | Does |
|---|---|
| `wto sandbox` | The sandboxes wto made, their state, and their projects. |
| `wto sandbox up` | Create or start this project's sandbox. A window's first launch does this too. |
| `wto sandbox recreate [-y] [<name>]` | Remake it from its current kits and settings. Ends its agents and drops its Docker caches and harness logins. |
| `wto sandbox stop \| rm [<name>]` | Stop it, or remove it and wto's state for it. |
| `wto sandbox refresh [<name> \| --all]` | Renew the registry logins now. |
| `wto sandbox init` | Write a starter `.agents/sandbox/` kit. |

`sbx policy log <name>` shows which hosts a sandbox was refused.

## The host bridge

`sbx/bridge.py` runs on `127.0.0.1` while sandboxes are in use (state in `~/.local/state/wto/sandbox/`). The shims in the sandbox call it for two things:

- **tmux**: only the forms the dotfiles hooks use (setting `@ai_state`, `@ai_state_at`, `@ai_waiting`, reading the session name), and only on the pane that launched the agent. That keeps `wto ls`, the status bar and `wto send` working.
- **`wto claim`**: `take`, `free`, `check`, `wait`, `status`, `define`, for a worktree of the sandbox's projects. A claim taken in a sandbox is freed when the process that took it dies.

Each sandbox has its own token for the bridge.

## Settings

Put these in `~/.localrc`. The `*_REF` values are 1Password references, read with the agents' service account by `sbx/secret`.

| Variable | Is |
|---|---|
| `WTO_SANDBOX_GITEA_TOKEN_REF` | The bot's Gitea token. |
| `WTO_SANDBOX_BOT_KEY_REF` | The bot's SSH private key, for signing commits. |
| `WTO_SANDBOX_BOT_NAME`, `WTO_SANDBOX_BOT_EMAIL` | The bot's commit identity; the harness is added to the name, as in `agent-bot (claude)`. |
| `WTO_SANDBOX_BEDROCK_KEY_REF` | A Bedrock API key for OpenCode. |
| `WTO_SANDBOX_OP_TOKEN_FILE` | The service account token file (default `~/.config/op/agents-service-account-token`). |
| `WTO_SANDBOX_DENY` | Hosts no sandbox may reach, space-separated, even in `open`. |
| `WTO_BRIDGE_PORT` | The bridge's port (default `47777`). |

## One-time setup

These change live systems, so they are yours to do:

1. **Network policy.** wto expects sbx's global policy to allow nothing, so that each sandbox gets only its tier's hosts. `dot update` warns while it allows anything. Switching wipes every global rule and ends running sandboxes: `sbx --no-input policy reset --force && sbx policy init deny-all`.
2. **Bot account on Gitea.** Create a user for the agents; give it write access to each sandboxed repository and nothing else. Create a token scoped to repositories and issues.
3. **Branch protection.** On each repository's default branch: no direct pushes and no merges for the bot. The forge kit's merge block is the second line of defense, not the first.
4. **Signing key.** Make an SSH key for the bot, add its public half to the bot account, and set it as a signing key there.
5. **1Password.** A vault for the agents holding the bot's token and key (and the Bedrock key); a service account with read access to that vault only; its token in `WTO_SANDBOX_OP_TOKEN_FILE`, mode 600.
6. **`~/.localrc`.** The settings above.

## Limits

- **Edits to the worktree are visible to the host** the moment the agent makes them. Running something from a worktree on the host (a script, a `just` recipe, a git hook it was not allowed to write) runs what the agent wrote. `.git/config` and `.git/hooks` are read-only inside the sandbox; the worktree is not.
- **`git push -u` cannot record the upstream** (the git config is read-only), though the push itself works. Push with the branch named each time.
- A kit change merged to the default branch reaches a sandbox only through `wto sandbox recreate`; `wto sandbox up` warns when its settings changed.
