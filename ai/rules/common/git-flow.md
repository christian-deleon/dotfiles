# Git flow

- Commit your own work as it lands, one logical change per commit, with
  Conventional Commits, following the `commit` skill. No ask is needed.
- Stage only what belongs in that commit; never `git add -A` or
  `git add .`. Leave alone changes you didn't make and anything the user
  staged.
- When the user wants to review first, or the project says commits need
  review, leave the changes uncommitted and propose the commits.
- When the user rejects a commit you made, fix the history rather than
  adding a revert: unpushed and near the tip, reset or amend and recommit;
  pushed or buried under later work, a revert commit is fine.
- When you name the next step, read `Merge to main:` in the project
  profile. With `review-required`, the next step is the merge request, not
  a merge.
- Land one issue or task as one merge request when it needs a code change.
  Open another only for a change that does not belong in it, or that must
  land first. Plan steps are commits, not merge requests.

## Where this session runs

Read the session-start layout line, or run `dot project where`, before
naming worktrees, windows or folders.

On a detached HEAD with no rebase or bisect, or a plain clone's default
branch, name the branch once the work is clear, by `New work:`:

| `New work:` | Do |
|---|---|
| `issue and branch` | File the issue with `capture-issue`, then create the branch with its number. No ask. |
| `branch` | Create the local branch. No ask. |
| `on request`, missing, or no profile | Offer a name once; create it when the user agrees. |

An explicit ask to file an issue, create a branch, commit, push or open a
merge request is the agreement: create the branch then. Name it by
`Branch naming`, with the issue number or Jira key after the type
(`fix/142-retry-backoff`). Never commit while detached, and never rename
a pushed branch.
