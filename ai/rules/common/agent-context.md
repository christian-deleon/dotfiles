# Agent context

Agent context is the rules, skills, subagents, hooks and `AGENTS.md` files
that steer agents. The user's global context lives in the dotfiles project
(`ai/`) and is installed into every harness they use: Claude Code, Grok,
OpenCode and Antigravity. A project's own `AGENTS.md` and profile hold only
what is true of that project.

- When the user corrects how you work and it could happen again, say where
  the lesson belongs and offer to put it there. A correction that repeats
  means a default is missing.
- Decide the scope first. This project only: its own agent files. Wanted
  everywhere: a dotfiles change, following the dotfiles `AGENTS.md`. Could
  be either: say where and why, show the draft, and wait.
- A lesson meant for every session goes into the dotfiles project, never
  only into one harness's memory or `/learn` store, which the other
  harnesses don't see.
- From another project, don't edit the dotfiles checkout: offer a dotfiles
  issue (the `issue` skill) or a worktree session for the change. The
  dotfiles repo is public: always show the draft, describe the pattern
  rather than the project, and include no project names, hosts, URLs,
  paths, code, logs or `AGENTS.md` lines.
- Work projects often carry copies of global rules for teammates. Finding
  one there doesn't make it project-only.
