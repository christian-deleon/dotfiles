# Stay in this session's worktree

The user works with **one tmux window per git worktree**: agent, shell, and
editor (LazyVim / LazyGit) all show that one checkout. Edits or commits that
land in another folder never appear in this window.

This session is pinned to the worktree you are running in:
`git rev-parse --show-toplevel` (same path as the pane's `@ai_wt` tag).

- **Write, commit, checkout, install, and verify only there.** Relative paths
  and tool edits resolve under that root.
- **Sibling worktrees and the project's primary checkout are off-limits for
  accidental writes** — even when an absolute path, a search hit, or a past
  message points at them. Reading another tree for comparison is fine;
  changing it without explicit user approval is not.
- **Explicit user permission overrides the pin.** If the user explicitly asks
  or authorizes you to edit a specific external path or repository, go ahead —
  and return to this root afterward if a command had to `cd` elsewhere.
- **Subagents inherit the pin.** Put this worktree root in every brief; do not
  let them invent or prefer sibling paths.
- **If you discover you wrote elsewhere, stop and tell the user.** Do not
  silently re-apply the same change here.

Outside a linked worktree (a plain single-clone session), the same rule still
means: stay in the repo root the session started in; do not wander into another
clone of the same project.

## Label the window

Inside tmux, run `wto title <what you are working on>` once the task is clear,
and again when it changes; also whenever the user asks. Keep it a few words: the
tab shows it instead of the branch name and cuts it at 20 characters. Never use
`tmux rename-window`.
