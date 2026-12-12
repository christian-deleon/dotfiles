---
name: merge-request
description: Open a merge request (pull request) for the current branch with a Conventional Commits title and a plain-language Intent / Changes body that records only what was done. Use for /merge-request, 'open a merge request', 'open a PR', 'publish this branch'. Detects the forge (GitHub, Gitea, GitLab) from the git remote.
argument-hint: "[issue number | base branch] (empty = from context)"
user-invocable: true
---

# /merge-request — open a merge request for this branch

Invoking this skill is the user's request to push the branch and open the merge
request. It does not authorize merging, force pushing, or touching any other
branch.

The most common failures are a title that is not a Conventional Commit, a body
that retells the diff line by line instead of saying why, sections filled
because the layout had them (verification nobody asked for, invented risks and
follow-ups), and a `Closes` line for an issue nobody named.

## 1. Find the branch, base and forge

```bash
git branch --show-current
git remote -v
git status --short
```

- On the default branch, or on a detached HEAD, stop and say so. Name the
  branch first per the `detached-session-folders` rule when that applies.
- Uncommitted changes: tell the user. Commit them with the `commit` skill only
  if they are part of this work.
- Base is the repo's default branch unless the user named another.
- Use `origin` unless it is unclear where the request belongs (fork with an
  `upstream`); then ask one question.

| Forge | Detect | Tool |
|---|---|---|
| GitHub | host is `github.com` or listed in `gh auth status` | `gh pr create` |
| Gitea / Forgejo | `gt auth status --host <host>` shows an account | `gitea` MCP server if present (per the `gitea-mcp` skill), else `gt pr create` |
| GitLab | host is `gitlab.com` or listed in `glab auth status` | `glab mr create` |

No CLI claims the host: stop and tell the user which login to run. No raw API
calls, no hunting for tokens. If a repo has its own template
(`.github/PULL_REQUEST_TEMPLATE*`, `.gitea/`, `.gitlab/merge_request_templates/`),
read it and tell the user it exists; the section layout below still applies
unless they say otherwise.

## 2. Read what the branch does

```bash
git log --oneline <base>..HEAD
git diff <base>...HEAD --stat
```

Read the commits and the diff itself. The Changes section comes from the
diff; the Intent comes from the conversation, the commit bodies, and the issue.

## 3. Title

A Conventional Commits 1.0.0 header, one line, for the branch as a whole:

```
<type>[(scope)][!]: <description>
```

- `feat` for a feature, `fix` for a bug fix; otherwise `docs`, `refactor`,
  `perf`, `test`, `build`, `ci`, `chore`, `style`, `revert`. Follow the `commit`
  skill's type and scope guidance, and match scopes already in `git log`.
- Imperative, lowercase start, no trailing period, under 72 characters.
- A breaking change gets `!` before the colon and a `BREAKING CHANGE:` line in
  the Notes section.
- One commit on the branch: its subject is usually the title. Several: write
  one header that covers them all, not the first commit's.

## 4. Body

Intent and Changes are required. Verification and Notes appear only when the
condition below is met. Keep this order, with Markdown `##` headings:

```markdown
## Intent
<One or two sentences: the problem and the outcome. Why, not how.>

Closes #<n>

## Changes
- <What changed, one bullet per logical change>

## Verification
<What was checked and what it showed, in words.>

## Notes
<A risk, rollback step, or follow-up the conversation raised.>
```

Write for a reviewer who has not seen the code: plain sentences, no function
names, test names, or command output.

- **`Closes #<n>`** only when an issue is tied to this work: the user named
  it, the branch name carries its number, or a commit footer references it.
  Otherwise leave the line out entirely and never guess a number. Use the
  forge's closing keyword (`Closes` works on GitHub, Gitea, and GitLab). For an
  issue in another repo, write `Closes owner/repo#<n>`. Use `Refs #<n>` when
  the merge should not close it.
- **Intent** states the why, so a reviewer who has not seen the conversation
  understands the change.
- **Changes** is behavior-level bullets, not file names or a diff narration.
- **Verification** only when the project calls for verification before a merge
  request (its `AGENTS.md`, contributing guide, or merge request template).
  Never add it because the layout or an issue mentions it. Then say in words
  what was checked and what it showed, or "Not run" and why; never invent a
  result.
- **Notes** only for a risk, rollback step, or follow-up the conversation
  actually raised. Nothing raised means no Notes section.
- No secrets, internal hostnames from other projects, or chat transcript. On a
  public repo, leave out anything the user treated as private.

## 5. Push and create

Write the body to a file outside the repo (the session scratch directory) and
pass it by file so Markdown needs no shell quoting.

```bash
git push -u origin <branch>
```

| Tool | Create |
|---|---|
| `gh` | `gh pr create -R owner/repo --base <base> --head <branch> --title "<t>" --body-file <f>` |
| `gt` | `gt pr create --host <host> -R owner/repo --base <base> --head <branch> --title "<t>" --description "$(cat <f>)"` |
| `glab` | `glab mr create -R owner/repo --target-branch <base> --source-branch <branch> --title "<t>" --description "$(cat <f>)" --yes` |
| `gitea` MCP | the pull request write tool's create method |

Check the CLI's `--help` if a flag is rejected; versions drift. Add labels or
reviewers only when the user asked or the project profile says so. If a merge
request for this branch already exists, update its title and body instead of
opening another.

## 6. Report

Give the merge request URL, the title, and whether it carries a `Closes` line.
If the push or create failed, say exactly what state the remote is in.
