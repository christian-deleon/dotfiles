---
name: next-issue
description: Start a session by picking the next issue to work on from the current repo's personal Gitea tracker: highest priority group first, oldest issue within it, skipping issues another window already has. Use for /next-issue, 'what should I work on', 'pick an issue', or at the start of a session in a personal project.
argument-hint: "[priority label prefix, default: priority]"
user-invocable: true
---

# /next-issue — pick the oldest issue in the highest priority group

The user opens a session in a personal project and wants the tracker to decide
what to work on: group the open issues by priority, take the highest group,
and within it take the issue that has been open the longest. The job is to
find that one issue, show it, and stop for a go-ahead. Nothing in the tracker
changes.

The most common failure is inventing a priority order the repo does not
define. Gitea has no priority field; priority lives in labels, and the order
comes from the labels' own names. Read them, do not guess.

## 1. Find the repo

Read `git remote -v` and parse host and `owner/repo` from `origin`. Follow the
`gitea` rule: this is for the personal Gitea only. If the host is not
claimed by `gt auth status --host <host>`, say so and stop; do not fall back
to another forge or to raw API calls. If the host does not respond, tell the
user to reconnect Netbird and stop.

## 2. Find the priority labels

List the repo's labels (`gitea` MCP label read, or `gt label list --host <host>
-R owner/repo`). Priority labels are those scoped under the prefix given as
the argument, default `priority` (`priority/high`, `priority: high`, `P1`).

Rank them from the names:

| Names look like | Order |
|---|---|
| critical / urgent, high, medium / normal, low | in that sense, most urgent first |
| `p0`, `p1`, `p2` … or numbered | lowest number first |

If there are no priority labels, or the order is not clear from the names,
ask one question (the real order, or whether to treat unlabeled issues as one
group) before continuing. Do not create labels.

## 3. Group and pick

List all open issues, not pull requests, with the fields `number`, `title`,
`created_at`, `labels`, `assignees`, `url`. Use a high `--limit` and page
until the result is short; the default of 30 silently truncates.

```bash
gt issue list --host <host> -R owner/repo --state open --kind issues \
  --limit 1000 --json number,title,created_at,labels,assignees,url
```

Then, with the Bash tool:

1. Put each issue in the group of its highest-ranked priority label. An issue
   with two priority labels counts in the higher one.
2. Issues with no priority label form a last group, "unprioritized".
3. Take the first non-empty group in rank order. Within it, sort by
   `created_at` ascending and take the first.

Prefer issues nobody is assigned to; if the oldest in the group is assigned to
someone else, mention it and pick the next oldest unassigned one as the
suggestion.

## 4. Skip issues another window already has

The user runs one tmux window per git worktree, and branches carry the issue
number right after the type (`fix/142-retry-backoff`). Before settling on an
issue, run `wto ls --json` and collect the `branch` of every worktree other than
this one, including idle ones. An issue is taken when one of those branches
carries its number as a whole number token (`142` in `fix/142-…`, not `1420`).
Match the number after the type, or after a Jira-style key if the project uses
one. Also check `git branch --list` for a local branch with that number and no
window, and mention it rather than treating it as taken.

Walk down the sorted list, then down the groups, and take the first issue that
is not taken. Name every issue you skipped for this reason and the window that
has it, so the user can see why the oldest one was passed over. If every open
issue is taken, say so and stop.

## 5. Show it and wait

Read the picked issue fully (body and comments) and report in plain sentences:

- which group it came from and how many issues that group has
- the issue's number, title, URL, age, and what it asks for
- any issues skipped because another window already has them
- the runner-up (next oldest in the group) in one line, in case the user wants
  a different one

Then ask whether to start on it. Do not assign it, relabel it, comment, or
start changing files until the user says go. Once they do, the work follows the
project's normal rules, including branch naming for the issue number.
