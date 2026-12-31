---
name: agent-files
description: Author skills/agents/hooks/rules/MCP in the dotfiles repo's ai/ for Grok, OpenCode, Claude Code, Antigravity, and Topsoil. Use for 'add a skill', 'new subagent', 'add a rule', 'add an MCP server', 'update the bash skill'. Not for `dot project` / `dot ai env` AGENTS overlays (see docs/dot-agent.md).
---

# Authoring AI Agent Files

> **Not `dot project` or `dot ai env`.** This skill authors content under the dotfiles repo's `ai/`.
> Per-project / per-env AGENTS.md overlays are a different system — see
> [docs/dot-agent.md](../../../docs/dot-agent.md), `dot project` and `dot ai env`.

This repo is the **single source of truth** for five peer harnesses: Grok Build, OpenCode, Claude Code, Antigravity CLI, and Topsoil. Each has its own installer that links or generates straight from `ai/` into its own tree; none reads another harness's files. The active profile's `items:` decides which harnesses a machine gets (`wsl-work` has no Claude). Grok's `[compat.claude]` stays off so Grok does not also scan the `~/.claude/` the Claude installer fills.

| Harness | Live path | Installer |
|---|---|---|
| **Grok Build** | `~/.grok/{skills,agents,hooks,rules}/`, `~/.grok/AGENTS.md`, `~/.grok/config.toml`; plus `~/.cursor/{skills,agents,rules,hooks.json,mcp.json}` for the desktop app when `~/.cursor` exists | `install_ai_grok` |
| **OpenCode** | `~/.config/opencode/skills/<name>`, `AGENTS.md`; `opencode.json` agents/instructions/mcp | `install_ai_opencode` (`cli/src/dotcli/ai/opencode.py`) |
| **Antigravity CLI** | `~/.gemini/config/{skills,agents,rules}/`, `AGENTS.md`, `hooks.json`, `mcp_config.json`; `~/.gemini/antigravity-cli/settings.json` | `install_ai_antigravity` |
| **Claude Code** | `~/.claude/{skills,agents,rules}/`, `CLAUDE.md`; `settings.json` hooks; `~/.claude.json` `mcpServers` | `install_ai_claude` |
| **Topsoil** | `~/.topsoil/skills/<name>/` (real dirs, file links), `TOPSOIL.md`, `AGENTS.md`; `settings.json` hooks; `mcp.json` | `install_ai_topsoil` |

MCP roster: `ai/mcp-servers.json.tpl`; the profile's `mcp:` block picks the servers and `generate_mcp_configs` writes that set to every enabled harness. Do not hand-edit `~/.claude.json`, `opencode.json` `mcp`, or Grok's `[mcp_servers.*]`.

## Decision tree

First decide whether it is a rule, a skill, an agent or a project fact, using "Agent context: what goes where" in the repo's `AGENTS.md`. Then:

Pick the reference file that matches the artifact, read it first, then act:

| User wants to… | Read | Source dir |
|---|---|---|
| Create or update a skill | [skills.md](skills.md) | `ai/skills/<name>/SKILL.md` |
| Create or update a subagent | [agents.md](agents.md) | `ai/agents/<name>.md` |
| Create a slash command | [commands.md](commands.md) | Author as a skill — user-invocable skills **are** slash commands |
| Wire up a hook | [hooks.md](hooks.md) | `ai/hooks/` |
| Add a rule / always-loaded instruction | [rules.md](rules.md) | `ai/rules/<category>/<name>.md` |
| Add or edit an MCP server entry | [mcp.md](mcp.md) | `ai/mcp-servers.json.tpl` |
| Apply changes to live config | [workflow.md](workflow.md) | body edits live; new items: `dot self update`; MCP: `dot ai mcp` |
| Mine this chat and optimize project and/or global agent context | `agent-optimize` skill | orchestrator → project files + this skill + `skill-review` |

Templates live in [`examples/`](examples/) — copy and edit, don't write from scratch.

## Universal rules

1. **Source of truth is the dotfiles repo's `ai/`, edited in a dotfiles worktree.** Never in production `~/.dotfiles` (see the `boundaries` rule), and never in `~/.grok/skills` (etc.), `~/.config/opencode/`, or `~/.claude/` — those are install targets.

2. **Nothing in a worktree is live.** Once the change lands on `origin/main`, `dot self update` pulls it into `~/.dotfiles` and re-links new skills/agents/hooks/rules (`install_ai_<h>` for each enabled harness). Restart the session if a skill *description* changed so catalogs reload. `dot ai mcp` forces an MCP regen after roster or profile `mcp:` changes.

3. **Author for every harness.** The body of any skill/agent/rule must read naturally in Grok, OpenCode, Claude Code, Antigravity, and Topsoil. Specifically:
   - Don't reference tools by brand. Say "the Read tool" or "the Bash tool", not "Grok's Read" or "OpenCode's bash".
   - Don't reference brand-specific UI affordances unless it's the only way to express the idea — and then name the harness (`grok inspect`, OpenCode Tab-cycle).
   - Don't pin to one harness's config file in the prose body (e.g. "edit `opencode.json`").
   - Harness-specific **frontmatter** is fine; each harness ignores keys it doesn't know. Subagents carry `tools:` plus OpenCode `permission:` / `mode:` where needed. Keep the body universal.
   - **Hook scripts are shared, registration is not.** Write the logic once under `ai/hooks/`, then register it for each harness — see [hooks.md](hooks.md).

4. **Mind the asymmetries** — these bite people:
   - **OpenCode has plugins, not hooks.** A shared hook script reaches OpenCode only through a plugin that calls it.
   - **Slash commands are skills.** Do not grow `ai/commands/`.
   - **Every harness auto-loads project `AGENTS.md`.** The per-env overlay links into `~/.grok/AGENTS.md`, `~/.config/opencode/AGENTS.md`, `~/.claude/CLAUDE.md`, `~/.gemini/config/AGENTS.md`, and `~/.topsoil/AGENTS.md` for each enabled harness. Do not author a project `CLAUDE.md` — if one sits next to `AGENTS.md`, Claude reads only the `CLAUDE.md`. Foreign repos may still have `CLAUDE.md` — migrate, don't author.
   - **Topsoil skills are real directories of file links.** User-level agents are not loaded yet.
   - **Don't save global lessons with Antigravity's `/learn`.** `/learn` writes directly into `~/.gemini/config/{rules,skills}/`, which bypasses `~/.dotfiles/ai/` (stranding new files in Antigravity alone, or getting overwritten on `dot self update`). Use `/agent-optimize` or `/skill-review` instead.

5. **Descriptions are triggers, not documentation.** Lead with the strongest use case, then 2–3 distinctive trigger phrases — not every variant. Aim for ~250–350 chars per skill. See [skills.md](skills.md).

6. **Don't invent fields.** Check the topic file before adding a new frontmatter key. Each harness ignores skill keys it doesn't recognize, so a harness-specific key on a shared `SKILL.md` is safe; it just does nothing elsewhere.

7. **Prefer editing existing files over creating new ones.** If a skill already exists for the topic, extend it. Only create a new skill/agent/rule when the responsibility is genuinely separate.

## Style conventions (this repo's voice)

Match the prevailing style of existing skills in `~/.dotfiles/ai/skills/`:

- **Open with a mental model paragraph.** One paragraph that frames what the tool is and isn't, before any tables or lists.
- **Call out the failure mode.** Many skills have a "the most common AI failure mode is X" sentence early. Use it when there's a stable mistake worth pre-empting.
- **Tables for schemas, code blocks for examples.** Don't prose-explain a frontmatter field if a table will do.
- **Direct and terse.** No "In this section we'll explore…". State the thing.

## When in doubt

Ask. The user knows their own conventions — when a request is ambiguous (user-level or project-level? extend an existing skill or create new?), ask one focused question before writing.
