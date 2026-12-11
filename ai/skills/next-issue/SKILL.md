---
name: next-issue
description: Start a session by picking the next issue to work on from the current repo's tracker (GitHub, Gitea, GitLab): highest priority group first, bugs before features, then oldest issue, skipping issues another window already has. Use for /next-issue, 'what should I work on', or 'pick an issue'.
argument-hint: "[priority label prefix, default: priority]"
user-invocable: true
---

# /next-issue — pick the next issue by priority, type, and age

The user opens a session in a project and wants the tracker to decide what to
work on: group the open issues by priority, take the highest group, and within
it put bugs before features and take the one that has been open the longest. The job is to find that one
issue, show it, and stop for a go-ahead. Nothing in the tracker changes, and
the window is not labeled with the issue until the user approves it.

This skill only recommends. It never works the issue: no reading the repo's
code, no reproducing, no diagnosing, no proposing a fix or plan. Everything
you say about the issue comes from its own text.

The most common failure is inventing a priority order the repo does not
define. Trackers here express priority in labels, and the order comes from the
labels' own names. Read them, do not guess.

## 1. Find the forge and repo

```bash
git remote -v
```

- Use `origin` by default. If there is also an `upstream` (or several remotes on
  different hosts) and it is unclear where issues belong, ask one question.
- Parse host and `owner/repo` (GitLab may nest: `group/subgroup/repo`) from the
  URL. No remote → stop and say so.

Match the host against what is installed and logged in:

| Forge | Detect | Tool |
|---|---|---|
| GitHub (github.com or Enterprise) | host is `github.com`, or listed in `gh auth status` | `gh` |
| Gitea / Forgejo | `gt auth status --host <host>` shows an account | `gitea` MCP server if this session has it (per the `gitea-mcp` skill), else `gt` |
| GitLab (gitlab.com or self-hosted) | host is `gitlab.com`, or listed in `glab auth status` | `glab` |

If no CLI claims the host, stop and tell the user which login to run
(`gh auth login`, `gt auth login --host <host>`, `glab auth login --hostname
<host>`). Do not fall back to raw API calls or go looking for tokens. If the
Gitea host does not respond, follow the `gitea-mcp` skill (tell the user to
reconnect Netbird and stop).

## 2. Find the priority labels

List the repo's labels with a high limit so nothing silently truncates at 30:

| Tool | Command |
|---|---|
| `gh` | `gh label list -R [host/]owner/repo --limit 1000 --json name` |
| `gt` | `gt label list --host <host> -R owner/repo --limit 1000` |
| `glab` | `glab label list -R owner/repo --per-page 100 --output json` (page with `--page` if 100 returned) |
| `gitea` MCP | the label read tool |

Priority labels are those scoped under the prefix given as the argument,
default `priority` (`priority/high`, `priority: high`, `P1`).

Rank them from the names:

| Names look like | Order |
|---|---|
| critical / urgent, high, medium / normal, low | in that sense, most urgent first |
| `p0`, `p1`, `p2` … or numbered | lowest number first |

If there are no priority labels, do not ask or create labels — treat all open
issues as a single group ("unprioritized") and pick the oldest one. Only ask
one question when priority labels exist and their order is not clear from the
names.

## 3. Group and pick

List all open issues (not pull or merge requests) with number, title, creation
timestamp, labels, assignees, and URL. Use a high limit and page if needed; the
default of 30 silently truncates.

| Tool | Command |
|---|---|
| `gh` | `gh issue list -R [host/]owner/repo --state open --limit 1000 --json number,title,createdAt,labels,assignees,url` |
| `gt` | `gt issue list --host <host> -R owner/repo --state open --kind issues --limit 1000 --json number,title,created_at,labels,assignees,url` |
| `glab` | `glab issue list -R owner/repo --per-page 100 --output json` (page with `--page` if 100 returned) |
| `gitea` MCP | the issue list/search tool (`state: open`, issues only) |

Note the JSON field names differ slightly by CLI: `gh` uses `createdAt` (with
`labels[].name`), `gt` uses `created_at` (with `labels[].name`), and `glab`
uses `iid`, `created_at`, `web_url`, and string `labels`.

Then, with the Bash tool:

1. Put each issue in the group of its highest-ranked priority label. An issue
   with two priority labels counts in the higher one.
2. Issues with no priority label form a last group, "unprioritized".
3. Take the first non-empty group in rank order. Within it, sub-group by type
   from the issue's labels — bugs first (e.g. `bug`, `type/bug`, `kind/bug`),
   then features/enhancements (e.g. `feature`, `enhancement`, `type/feature`),
   then any remaining issues — and sort each sub-group by creation timestamp
   ascending. Take the first issue.

Prefer issues nobody is assigned to; if the oldest in the group is assigned to
someone else, mention it and pick the next oldest unassigned one as the
suggestion.

## 4. Skip issues another window already has

Always run this step; it is the reason the user can open several windows and
run `/next-issue` in each. Other windows show their issue in two places:

- **Branch.** Branches carry the issue number right after the type
  (`fix/142-retry-backoff`), or after a Jira-style key if the project uses one.
- **Window label.** A window still on a detached HEAD has no branch yet. It
  marks its pick with `wto title`, which `wto ls --json` reports as
  `session.title` (`#142 retry backoff`).

Run `wto ls --json` and look at every worktree other than this one, idle ones
included. An issue is taken when another worktree's `branch` or
`session.title` carries its number as a whole token (`142`, not `1420`). Also
check `git branch --list` for a local branch with that number and no window,
and mention it rather than treating it as taken.

Walk down the sorted list, then down the groups, and take the first issue that
is not taken. If every open issue is taken, say so and stop. Name every issue
you skipped and the window that has it, so the user can see why the oldest one
was passed over.

Do not label this window yet. A recommendation is not a claim: the window
takes an issue only once the user says go (step 5).

## 5. Show it and wait

Read the picked issue fully (body and comments):

| Tool | Read one |
|---|---|
| `gh` | `gh issue view <n> -R [host/]owner/repo --comments` |
| `gt` | `gt issue view <n> --host <host> -R owner/repo --comments` |
| `glab` | `glab issue view <n> -R owner/repo --comments` |
| `gitea` MCP | the issue read tool |

Report in plain sentences:

- which group it came from and how many issues that group has
- the issue's number, title, URL, age, and what it asks for
- any issues skipped because another window already has them
- the runner-up (next issue in that sorted order) in one line, in case the user
  wants a different one

Summarize what the issue says, not what you think is wrong. Do not open source
files, run commands against the project, or speculate about causes or fixes,
even when the issue is a bug whose cause looks obvious. Investigation starts
only after the user says go.

Then ask whether to start on it, and stop. Do not label the window, assign
the issue, relabel it, comment, or change files until the user says go.

When the user says go on an issue (this one or another they name), claim it:

1. Run `wto ls --json` again. If another window's label or branch now carries
   that number, it was claimed while you waited: say which window has it and
   offer the next untaken issue instead.
2. Otherwise label this window so other windows skip it:

   ```bash
   wto title "#<n> <few words of the title>"
   ```

From there the work follows the project's normal rules, including branch
naming for the issue number.
