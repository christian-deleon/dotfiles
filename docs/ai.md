# AI Config (`ai/`)

Shared AI agent configuration for five peer harnesses: **Claude Code**, **Grok Build**, **OpenCode**, **Antigravity CLI**, and **Topsoil**. One source in `~/.dotfiles/ai/` (skills, agents, rules, hooks, MCP roster); each harness has its own installer that links or generates from it into the harness's own tree. No harness reads another's files.

## Directory Structure

```
ai/
├── agents/              # Subagent definitions (markdown + YAML frontmatter)
├── models.yaml          # Model and effort per job, per harness
├── skills/              # Shared skills (each dir has SKILL.md + optional companions)
├── rules/
│   └── common/          # Always-on rules (flattened per harness)
├── hooks/               # Hook scripts shared by the harnesses, plus Grok's dotfiles.json
├── mcp-servers.json.tpl # MCP roster (1Password op:// secrets)
├── playwright-mcp.config.json
└── scripts/
    ├── aws_mcp_grok_shim.py          # strips aws___ tool prefixes so Grok registers them
    └── bedrock_grok_proxy.py         # work-machine Bedrock SSE filter
```

The installers that read `ai/` are Python, in `cli/src/dotcli/ai/` (one module per harness, plus `mcp.py`, `env.py` and `tool.py`).

Authoring details live in the **`agent-files` skill** at `ai/skills/agent-files/`.

## Which harnesses a machine gets

Harnesses are manifest items (`claude`, `grok`, `opencode`, `antigravity`, `topsoil`). With an active profile, the profile's `items:` decide: only listed harnesses are configured, refreshed on `dot self update`, and fed MCP, and `dot self install <harness>` refuses one the profile leaves out. Without a profile, whatever is installed is configured. The registry lives in `cli/src/dotcli/ai/harness.py`.

| Profile | Harnesses | `ai.default` |
|---|---|---|
| omarchy-personal | claude, grok, opencode, antigravity, topsoil | claude |
| wsl-personal, macos-personal, dev-server | claude, grok, opencode, antigravity | claude |
| wsl-work | grok, opencode, topsoil (Claude Code is not allowed there) | topsoil |

`ai.default` is written to `~/.localrc` as `AI_TOOL` / `AI_TOOL_RESUME` (used by `tav`, `wtc` and `wta`) only when `~/.localrc` has no `AI_TOOL` yet. `dot ai tool [TOOL]` overrides it; its picker lists only enabled harnesses.

A project can set its own default with `dot project harness [TOOL]`. That lives in `agent-files/projects/<project>/harness` and is what `tav`, `wtc` and `wta` launch when the worktree has no saved harness. `-t` still overrides one call. A worktree that already saved a harness keeps it. A harness the machine profile leaves out is refused when set, and ignored at launch with a warning. `dot project harness --clear` drops the project default.

## Per harness

### Claude Code

`dot self install claude` runs the native installer (`https://claude.ai/install.sh`) and `install_ai_claude`:

| Source | Target |
|--------|--------|
| `ai/skills/<name>/` | `~/.claude/skills/<name>` (per-directory symlink; `skills/synced/` is Claude's and is left alone) |
| `ai/agents/*.md` | `~/.claude/agents/` (symlink, or a rendered file for an agent with a `job:`) |
| `ai/rules/**/*.md` | `~/.claude/rules/<basename>.md` (flattened) |
| `ai/hooks/*.sh` (tmux waiting flag, `session_state.sh`, host boundary) | merged into `~/.claude/settings.json` `hooks`, plus blank commit/PR attribution and `Read` denies for `~/.ssh`, `~/.aws` and `~/.config/op` |

Do not add a project `CLAUDE.md`. Claude Code reads a repo `AGENTS.md` on its own, and ignores it when a `CLAUDE.md` is also present in that directory or a parent.

`cl` is `claude`. `cca` is `claude --permission-mode bypassPermissions`.

### Grok Build

"Grok Build" names two products: the CLI (`grok`) and a desktop app whose agent host is Cursor's (ignoring `~/.grok/config.toml`, `~/.grok/rules/`, and `~/.claude/rules/`). Both belong to the `grok` harness; the desktop app's `~/.cursor/` sync runs only when `~/.cursor` already exists (the app creates it).

`install_ai_grok`:

| Source | Target |
|--------|--------|
| `ai/skills/*` | `~/.grok/skills/` (and `~/.cursor/skills/` when `~/.cursor` exists) |
| `ai/agents/*.md` | `~/.grok/agents/` (symlink, or rendered for a `job:`), plus `~/.cursor/agents/` when `~/.cursor` exists (rendered with unquoted `model:` and `readonly: true` for read-only agents so Cursor's host neither fails on quotes nor falls back to `~/.claude/agents/`) |
| `ai/hooks/*` | `~/.grok/hooks/` (`dotfiles.json` registers the scripts; Grok CLI reads only `*.json` there), plus `sessionStart`, `preToolUse`, and `stop` merged into `~/.cursor/hooks.json` when `~/.cursor` exists |
| `ai/rules/**/*.md` | `~/.grok/rules/<basename>.md` (flattened), plus `alwaysApply: true` `.mdc` files in `~/.cursor/rules/<stem>.mdc` when `~/.cursor` exists |
| `grok/.grok/pager.toml` | `~/.grok/pager.toml` (symlink) |
| `grok/.grok/keybindings.toml` | `~/.grok/keybindings.toml` (symlink); needs `[features] keybindings = true` from `base.toml` |
| `grok/.grok/config.toml` | seed `~/.grok/config.toml` **only if missing** (Grok mutates the live file) |
| `grok/.grok/base.toml` | merged into the live config on every install |
| `grok/.grok/overlays/<profile>.toml` | Grok-only settings merged after the base (e.g. `wsl-work` GovCloud Bedrock models); profile wins on conflict. MCP tables here are ignored — MCP comes from the profile. |
| `grok/.grok/trusted_folders.toml` | merged into live `~/.grok/trusted_folders.toml` |
| `grok completions bash` output | `$XDG_DATA_HOME/bash-completion/completions/grok`, loaded on the first <kbd>Tab</kbd> instead of on every shell start |

`[compat.claude]` is forced off: the Claude installer fills `~/.claude` from the same sources, so Grok scanning it would load everything twice. `[compat.cursor]` `rules` and `hooks` are forced off because `~/.cursor` holds the desktop app's copies of what `~/.grok` already has; this also stops the CLI reading a project's own `.cursor/rules/`, `.cursorrules` and `.cursor/hooks.json`. `[folder_trust] enabled = false` is forced the same way (and `GROK_FOLDER_TRUST=0` in `.commonrc`) so Grok does not block on the per-directory trust modal. Each git worktree is a separate workspace; parent grants do not cover `wtc` windows. `gra` / `tav` also pass `--trust`.

### OpenCode

Picking `opencode` stows the OpenCode package, then `install_ai_opencode` (skipped until `~/.config/opencode` is stowed):

1. `ai/skills/<name>/` → `~/.config/opencode/skills/<name>` (per-directory symlinks in the stowed package's gitignored `skills/`)
2. `opencode.json` is built from `opencode.json.tpl` (`.provider`, `.providers`, `.plugins`), `agent` (from `ai/agents/*.md`, with each job agent's model and variant) and `instructions` (paths of `ai/rules/**/*.md`); the live file's other keys (such as `mcp`) are kept

OpenCode also reads `~/.claude/skills` natively. Same-named skills resolve by precedence to the same files, so the overlap is harmless.

Tracked template is `opencode/.config/opencode/opencode.json.tpl`. Live `opencode.json` is gitignored (MCP secrets). Agent/provider keys still use the 1.x names OpenCode 2 accepts; MCP is written in the 2.0 shape (`mcp.servers`). 1.x-only fields such as `whitelist` and model `reasoning` are ignored by 2.0, so don't add them.

Other tracked OpenCode 2 files:

| File | Role |
|---|---|
| `cli.json` | TUI settings (theme, diff view, sidebar). Replaced `tui.json` in 2.0; the TUI writes to it from Ctrl+P → Open settings. |
| `plugins/model-allowlist/index.js` | 2.0 config has no per-provider model allow-list. The template's `plugins` entry passes provider ID → model IDs to keep (the three `deleon-*` Bedrock profiles); this server plugin hides the rest of that provider's catalog. |
| `plugins/notify-sound/tui.js` | Runs `ai/hooks/stop_notify.sh` when a root session this TUI shows goes idle. OpenCode has plugins, not hooks; a TUI plugin because the 2.0 server is one shared background process with the wrong `TMUX_PANE`. |

On Omarchy the binary comes from its `~/.local/bin/opencode` mise wrapper. 2.0 is not on the aqua/GitHub-releases backend Omarchy uses, so switch the wrapper with `omarchy-mise-install npm:@opencode/cli opencode`, then set `"npm:@opencode/cli" = { version = "latest", allow_builds = ["@opencode/cli"] }` in `~/.config/mise/config.toml` (its postinstall fetches the native binary) and `mise unuse --no-prune -g opencode`.

| Provider | Models | Auth | Notes |
|---|---|---|---|
| `amazon-bedrock` | `deleon-*` | OpenCode `/connect` amazon-bedrock (sets `AWS_BEARER_TOKEN_BEDROCK`) | Commercial `us-east-1`. ARNs use `{env:BEDROCK_AWS_ACCOUNT_ID}` from `~/.localrc`. Omitted when that var is unset. |
| `amazon-bedrock-gov` | `work-*` | `WORK_BEDROCK_API_KEY` or `GROK_BEDROCK_API_KEY`, or `/connect` → Other → `amazon-bedrock-gov` | GovCloud OpenAI endpoint, Responses adapter (`@opencode/ai/providers/openai-compatible/responses`). Chat Completions does not return Grok reasoning text. **Not** the native Bedrock SDK — a single `AWS_BEARER_TOKEN_BEDROCK` would send the personal key to GovCloud. |
| `genai-mil` | `gemini-*` (copied from the GenAI.mil model catalog) | `GENAI_MIL_API_KEY` in `~/.localrc` on the work machine, or `/connect` → Other → `genai-mil` | OpenAI-compat endpoint `https://api.genai.mil/v1`. |

Claude models on `amazon-bedrock` declare explicit `low`…`max` variants that send `thinking: {type: adaptive}` plus `output_config.effort` through `additionalModelRequestFields`. The ARN models are not in OpenCode's catalog, so only the declared variants exist. Personal Grok variants use `reasoningConfig` instead; Claude rejects that shape. Work Grok variants send `reasoningEffort`, `reasoningSummary`, and `include: ["reasoning.encrypted_content"]` on the Responses adapter.

`dot self update` / `dot self install opencode` regenerates the live file, writing it only when it changes (mode 600 from the start). The 2.0 background service cannot watch `~/.config/opencode` because it is a stow symlink, so the installer runs `opencode reload` when the file changed, at most once per run.

### Antigravity CLI

`dot self install antigravity` runs `scripts/tools/install-antigravity.sh`: the same release manifest and SHA-512 check as Google's installer, minus its `agy install` step, which appends PATH lines to shell rc files. `agy` updates itself afterwards. Then `install_ai_antigravity`:

| Source | Target |
|--------|--------|
| `ai/skills/<name>/` | `~/.gemini/config/skills/<name>` (per-directory symlink; Omarchy's own `omarchy*` links there are left alone) |
| `ai/agents/*.md` | `~/.gemini/config/agents/` (symlink, or a rendered file for an agent with a `job:` or with `tools:` / `hooks:` / `mode:`) |
| `ai/rules/**/*.md` | `~/.gemini/config/rules/<basename>.md` (`trigger: always_on` stub that `@[label](path)`-includes the canonical file) |
| `ai/hooks/*.sh` | the `dotfiles` entry of `~/.gemini/config/hooks.json` (other entries kept) |
| CLI defaults | non-default keys (`$schema`, `clearScrollbackOnResize: false`, `pickerGrouping: "grouped"`) merged into `~/.gemini/antigravity-cli/settings.json` |

`~/.gemini/config/` is shared with the Antigravity App and IDE. `agy` silently skips an agent whose `tools:` is Claude's comma string or whose `hooks:` is Claude's shape, so those keys are dropped from its copies; `mode: subagent` is translated to `mainAgent: false` so helper subagents stay out of `/agents`'s primary chat picker. `agy` ignores Claude's `disallowedTools:`, so read-only agents (`planner`, `reviewer`, `scout`, `ticket-scout`, `monitor`) rely on their system prompts under Antigravity. Because rendered rules `@[label](path)`-include `ai/rules/` directly, body edits are live without `dot self update` (only adding or removing a rule file needs `dot self update`).

Antigravity has no prompt-submit, notification, or session-end hook events. `PreInvocation` stands in for prompt submit, a `PreToolUse` on `ask_question` flags the window and marks the session blocked, and `dot wt` marks the pane exited when `agy` quits. Permission prompts raise no event, so `dot agent send` cannot see them. Its `Stop` hook blocks with `{"decision": "continue"}`; `issue_close_gate.sh` picks that shape when the payload has `terminationReason`, and `Stop` hooks skip turns with `fullyIdle: false` while background tasks or subagents are still running.

`dot wt` pre-trusts each worktree in `~/.gemini/antigravity-cli/settings.json` `trustedWorkspaces` (seeding the file when missing) and checks `~/.gemini/antigravity-cli/cache/last_conversations.json` so `wta` resumes existing Antigravity conversations with `ag -c`.

`ag` is `agy`. `aga` is `agy --dangerously-skip-permissions`.

### Topsoil

`dot self install topsoil` runs `scripts/tools/install-topsoil.sh`: `gh release download` from the repo named by `TOPSOIL_RELEASE_REPO` (environment or untracked `~/.localrc`), SHA-256 check against `SHA256SUMS`, install to `~/.local/bin/topsoil`. The release repo is not named in this public tree. It skips when `topsoil` is already present so `topsoil upgrade` owns later updates. Then `install_ai_topsoil`:

| Source | Target |
|--------|--------|
| `ai/skills/<name>/` | `~/.topsoil/skills/<name>/` as a real directory whose files are symlinks |
| `ai/rules/**/*.md` | `@~/…` includes in `~/.topsoil/TOPSOIL.md` |
| env `AGENTS.md` | `~/.topsoil/AGENTS.md`, included from `TOPSOIL.md` as `@~/.topsoil/AGENTS.md` |
| `ai/hooks/*.sh` | merged into `~/.topsoil/settings.json`, plus `Read` denies for `~/.ssh`, `~/.aws` and `~/.config/op` |
| attribution | blank `commit` / `pr` in `~/.topsoil/config.json`; region, profile and model stay as they are |
| MCP | `~/.topsoil/mcp.json` `mcpServers` |

Topsoil does not load user-level agents yet, so `ai/agents/` is left alone. Interactive TUI mode does not take an initial prompt: `tav "…"` and `wtc <branch> "…"` warn and open the session without it. `to` is `topsoil`. `toa` is `topsoil --permission-mode bypass`.

## Models per job

`ai/models.yaml` names a model and effort for each job (`plan`, `implement`, `review`, `small`, `monitor`), once per harness. Nothing else in `ai/` names a model:

- An agent sets `job: <name>` in its frontmatter. The Claude and Grok installers render it into a real file with that job's `model` and `effort` instead of a symlink; the OpenCode generator sets `model` and `variant` (the effort, which must be a variant the provider declares). Antigravity agents take only a model tier (`pro`, `flash`), so its agent rendering drops `effort`. A job with no entry for a harness leaves the agent on the session's model.
- `dot wt new -j <job>` starts a session on the job's model and effort for the harness that launch uses (the project's, else `$AI_TOOL`); `-m` / `-e` override it. OpenCode takes no per-session model; Antigravity's `model` field is an agent tier (`pro`, `flash`), so `-j` passes `--effort` and an optional `cli_model` (an id from `agy models`) as `--model` (`-m` overrides).
- Skills name jobs (`wtc` picks one per task).

A profile's `models:` block replaces single job + harness entries for that machine (`wsl-work` puts every job on GovCloud Grok 4.7). The installer writes the merged table to `~/.local/state/dotfiles/ai-models.json`, which `dot wt new` reads. After editing either file, run `dot self update`: rendered agents do not follow edits to `ai/agents/` until then. A rendered agent is rewritten only when its content changes, and kept as it is when `ai/models.yaml` cannot be read.

The planner, implementer, reviewer, scout, and monitor agents carry the `plan`, `implement`, `review`, `small`, and `monitor` jobs (`ticket-scout`, which searches Jira and Confluence so the results stay out of the main session, also carries `small`); the `plan-implement-review` skill runs the first three, and any session hands `monitor` a wait on a job, deploy, or CI run so it paces its checks to the time left.

## Per-env instructions

`dot ai env link <name>` links `agent-files/env/<name>/AGENTS.md` straight into each enabled harness's user instructions file (`~/.claude/CLAUDE.md`, `~/.grok/AGENTS.md`, `~/.config/opencode/AGENTS.md`, `~/.gemini/config/AGENTS.md`, `~/.topsoil/AGENTS.md`) and env skills into each skills dir. Topsoil env skills are real directories of file links, same as `ai/skills`. See [dot-agent.md](dot-agent.md).

## Worktree sessions

One agent session per worktree, each in its own tmux window (`wtc` starts one, `wta` goes back to one). These pieces keep track of them:

| Piece | Role |
|---|---|
| `dot wt` | Sessions (`new`, `open`, `layout`), the roster (`ls`), a command in every worktree (`each`), rebasing worktrees onto the default branch (`rebase`), closing merged sessions (`close`). |
| `dot agent` | Messages with an origin header (`send`, `header`), window labels (`title`), shared-resource claims (`claim`). |
| `ai/hooks/session_state.sh` | Records working / idle / blocked / exited on the AI pane, so `dot agent send` never types into a question or a dead pane. A turn that ends on an API error (`StopFailure`) or, in Grok, a user interrupt (`StopCancelled`) counts as idle. |
| `ai/hooks/session_start_layout.sh` | SessionStart (Claude Code and Grok): adds `dot project where` to the agent's context, so it knows whether it is in a bare project or a plain clone, which folder, whether tmux is there and whether [recall](recall.md) covers it, instead of assuming. Silent outside a git repository. Antigravity and OpenCode rely on the `git-flow` rule's "run `dot project where`". |
| `ai/hooks/issue_close_gate.sh` | Stop gate (Claude Code, Grok and Antigravity): once an issue branch (`fix/142-…`) has its commits in the default branch, the session cannot end a turn while issue #142 is still open on the tracker. Lets the stop through when the tracker can't be reached, or while the closing comment waits on the owner. Once the issue reads closed it writes `<git-common-dir>/orchestrate/issue-close/<branch>.closed` and stops asking; the tracker CLI that worked is cached per host under `$XDG_CACHE_HOME/dotfiles/issue-tracker/`. OpenCode has no hooks, so there it is the `/closeout` step alone. |
| `ai/rules/common/boundaries.md` | How every session tells a peer message from the user ("Other sessions"). |
| `/closeout` | Run in a feature session when done: merge (if the project allows), close the branch's issue with a short comment, free claims, then report in a fixed template: what landed, every open item (unfinished work, changes not yet applied, unanswered suggestions and questions, unfixed findings) and what to clean up. |
| `/onboard` | Run once per project: write its project profile. |

Messages use the harness's own session messaging where the receiver has it (Claude Code between Claude sessions; the OpenCode server for OpenCode) and a bracketed paste into the tmux pane otherwise (Grok). State that must survive restarts lives in `<git-common-dir>/orchestrate/`, which every worktree shares and git never tracks.

**Project profile.** Project specifics never go into `ai/`. `/onboard` writes the project profile to its own file, `.agents/profile.md` in the repo, or `profile.md` in the project's `dot project` overlay (always, for a work project, whose files `/onboard` never changes), so sessions load it only when a skill needs it (`dot project profile` prints it). It records kind (personal, work, public), issue-draft review, merge policy, tracker and priority, model default and limits, shared resources, branch naming, how a new effort starts (`New work:` issue and branch, local branch only, or on request; read by the `git-flow` rule; an explicit publish or merge-request ask still creates the branch without a second confirmation), whether sessions may push work branches and open merge requests unasked (`Publish work:`, default `ask`). `/capture-issue` and `/closeout` read it; without one they use cautious defaults (drafts reviewed, merges asked).

## MCP

Roster is `ai/mcp-servers.json.tpl`. The active profile's `mcp:` block is the only source of truth for what is on:

```yaml
mcp:
  enable: [context7, firecrawl, kubernetes]
  override:
    kubernetes:
      command: kubernetes-mcp-server   # command without args drops the roster args
```

Without a profile (or a profile without `mcp:`), the roster entries marked `"default": true` (context7, firecrawl) are on. `generate_mcp_configs` (`cli/src/dotcli/ai/mcp.py`; post_install on each harness item, or `dot ai mcp`) applies the overrides, resolves 1Password secrets for the enabled servers only, and writes exactly that set to every enabled harness:

- `~/.claude.json` `mcpServers` (roster servers not enabled are removed; servers you added by hand stay)
- `~/.grok/config.toml` `[mcp_servers.*]`, for the Grok Build CLI (enabled names are also taken out of `[tools] disabled_mcp_servers`)
- `~/.config/opencode/opencode.json` `mcp.servers`
- `~/.gemini/config/mcp_config.json` `mcpServers` (`url` / `headers` for remote servers; servers you added by hand stay)
- `~/.topsoil/mcp.json` `mcpServers` (Claude's stdio/http/sse shape; hand-added and built-in connectors stay)
- `~/.cursor/mcp.json` `mcpServers`, for the Grok Build desktop app, whose agent host is Cursor's and ignores `~/.grok/config.toml`; written with the `grok` harness, only when `~/.cursor` exists (the app creates it), same merge as Antigravity

A server switched on in a harness's own UI is reset on the next regen. Regen is skipped while the roster, the profile's `mcp:` block, and the harness list are unchanged and every harness still has what it was last given; `dot ai mcp` forces it. Unresolved `op://` refs are dropped when `op` is missing.

The `gitea` entry reads host and token from one 1Password item and is for the personal Netbird-only Gitea; see the `gitea-mcp` skill. `gt` (the `gitea-cli` item) logs in from the same item (`install_gitea_cli_login`, `dot self install gitea-cli`). `wsl-work` runs the local `kubernetes-mcp-server` binary because npm/`npx` is blocked there. `atlassian` is the community `mcp-atlassian` server (Data Center and Cloud); `wsl-work` enables it, and the linked env's `mcp.json` supplies the site URLs and token commands. See [dot-agent.md](dot-agent.md).

## Adding Content

> **Use the `agent-files` skill.** Source of truth is the repo's `ai/`, edited in a worktree and never in production `~/.dotfiles` (see [architecture.md](architecture.md#production-checkout-and-worktrees)).

**Agent** — `ai/agents/<name>.md` with frontmatter `name`, `description`, optional `job` / `tools` / `disallowedTools`. Pin a model through `job:`, not `model:`.

**Skill** — `ai/skills/<name>/SKILL.md`. Slash commands are skills in every harness that has them.

**Rule** — `ai/rules/<category>/<name>.md` (always-on). Basenames must be unique: rules are flattened.

**Hook** — `ai/hooks/<event>_<name>.sh`. Grok needs an entry in `ai/hooks/dotfiles.json`; Claude needs an entry in `_HOOKS` in `cli/src/dotcli/ai/claude.py`; Antigravity needs one in `ensure_hooks` in `cli/src/dotcli/ai/antigravity.py`; Topsoil needs one in `_HOOKS` in `cli/src/dotcli/ai/topsoil.py`; OpenCode needs a plugin.

## Applying Changes

Edits under `ai/` to files that are already linked are live immediately. After adding a **new** skill/agent/rule:

```bash
dot self update     # pull + re-link every enabled harness
```

MCP roster or profile `mcp:` change: `dot ai mcp`. Restart the agent session after adding a skill or changing a skill *description*.
