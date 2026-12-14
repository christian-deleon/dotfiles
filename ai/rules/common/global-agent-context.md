# Global agent context lives in ~/.dotfiles

Most of the user's agent context (rules, skills, subagents, hooks, MCP roster,
plus shell and desktop config) lives in one repo: `~/.dotfiles`, installed into
every harness. A project's own agent files hold only what is true of that
project.

`~/.dotfiles` is production: the live checkout every harness and shell reads.
Never edit, commit or switch branches there. Every change to it, asked for in
this project or any other, is made in a `wto` worktree of the dotfiles project
(its clone in the projects folder), lands on `origin/main`, and goes live when
`dot update` pulls it into `~/.dotfiles`. From another project, offer an issue
or a worktree session for the change instead of editing. The exception is the
private `agent-files` submodule: `dot agent` and `/onboard` write it in place,
because worktrees do not check it out. Work projects are the exception: they often carry copies of global
rules and skills for teammates, so finding something there does not make it
project-only.

## When the user wants to change agent context

Don't assume a change belongs in the current project. Decide its scope first:

| Scope | Do |
|---|---|
| Clearly this project only (its layout, commands, conventions) | Change the project's agent files as usual. |
| Clearly global (a workflow, preference, or skill wanted everywhere) | Offer a `~/.dotfiles` issue (below). Don't write it into this project. |
| Could be either | Ask: say where you think it belongs and why, show the draft, and wait for explicit approval before writing anything. |

## Offer dotfiles issues

Also offer to draft a `~/.dotfiles` issue, once and in one line, when a global
rule or skill contradicts the project's `AGENTS.md` or misfires, or when the
user is frustrated with a tool, alias, prompt, or agent behavior the dotfiles
set up. Then keep going with the current task. Skip the offer when the session
is already in a dotfiles worktree and can just make the change.

If they agree, draft it with the `issue` skill, targeting the dotfiles repo.
That repo is **public**: always show the draft and wait for approval, whatever
any project profile says. Sanitize and generalize everything in it:

- Describe the pattern, not the project. No project or repo names, employer,
  hosts, URLs, internal tools, ticket keys, paths, or anything private.
- Never paste code, config, logs, prompts, or `AGENTS.md` lines from the
  project. Where an example helps, invent a generic one that shows the same
  point.
