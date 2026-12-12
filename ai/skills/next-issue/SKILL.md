---
name: next-issue
description: Start a session by picking the next issue to work on from the current repo's tracker (GitHub, Gitea, GitLab): highest priority group first, then judgment within it, skipping issues already being worked on (another window, an open pull or merge request, a pushed branch) or that would conflict with that work; once approved, checks whether it is already fixed and recommends next steps. Use for /next-issue, 'what should I work on', or 'pick an issue'.
argument-hint: "[priority label prefix, default: priority]"
user-invocable: true
---

# /next-issue — pick the next issue by priority, then judgment

The user opens a session in a project and wants the tracker to decide what to
work on: group the open issues by priority, take the highest group, and within
it judge which issue matters most next. The job is to find that one
issue, show it, and stop for a go-ahead. Nothing in the tracker changes, and
the window is not labeled with the issue until the user approves it.

Until the user approves an issue, this skill only recommends: no reading the
repo's code, no reproducing, no diagnosing, no proposing a fix or plan.
Everything you say about the issue comes from its own text. Once they approve,
step 6 investigates it, still without changing anything.

The user reads your answers instead of the issue: they have not opened it and
will not. Every answer must make sense without it.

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
| `gitea` MCP | the label read tool, paged (below) |

Gitea caps every page at its server limit (often 50) whatever `per_page` asks
for, and its MCP list tools give no total or next-page link. Request page 1,
2, 3 … until one comes back empty; never stop because a page was shorter than
requested. This applies to every Gitea MCP list in this skill.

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
| `gitea` MCP | the issue list tool (`state: open`, `type: issues`), paged until empty |

Note the JSON field names differ slightly by CLI: `gh` uses `createdAt` (with
`labels[].name`), `gt` uses `created_at` (with `labels[].name`), and `glab`
uses `iid`, `created_at`, `web_url`, and string `labels`.

Before grouping, note how many issues you collected and the lowest and highest
issue numbers; the Reasoning states them so a cut-off list is visible.

Then group them with the Bash tool and order the top group yourself:

1. Put each issue in the group of its highest-ranked priority label. An issue
   with two priority labels counts in the higher one.
2. Issues with no priority label form a last group, "unprioritized".
3. Take the first non-empty group in rank order and order it by judgment, not
   by a fixed type ranking. Projects name types differently (`type/chore`,
   `kind/cleanup`, `docs`, or none at all), so read the repo's type labels and
   their descriptions for what each means here. First comes what costs most
   to leave undone, judged from each issue's title, labels and text:
   - something broken before new capability or upkeep, whatever the repo
     calls those
   - work that unblocks other open issues before work that unblocks nothing
   - work on the project's core purpose (README, `AGENTS.md`, open milestones)
     before side work

   Age breaks ties. You must be able to explain the order in a sentence. Never
   let a type rank above another just because of its name.

Prefer issues nobody is assigned to; if the first in the order is assigned to
someone else, mention it and suggest the next unassigned one.

## 4. Skip issues already in progress or that would conflict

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

Work can also be in progress where `wto` cannot see it: on another machine, or
in a session that was closed. An issue is also taken when an open pull or merge
request closes it, mentions `#<n>` in its title or body, or has a branch
carrying its number, or when a branch on the remote carries its number:

| Tool | Open pull / merge requests |
|---|---|
| `gh` | `gh pr list -R [host/]owner/repo --state open --limit 1000 --json number,title,body,headRefName,closingIssuesReferences,files,updatedAt,url` |
| `gt` | `gt pr list --host <host> -R owner/repo --state open --limit 1000 --json number,title,body,head,updated_at,url`; files with `gt pr diff <n> --name-only` |
| `glab` | `glab mr list -R owner/repo --per-page 100 --output json` (`iid`, `title`, `description`, `source_branch`, `updated_at`, `web_url`); files from `glab mr diff <iid> --raw` |
| `gitea` MCP | the pull request list tool (`state: open`), paged until empty; the read tool for one |

```bash
git ls-remote --heads <remote>
```

Name each one skipped this way with its link and when it was last updated, so
the user can spot abandoned work and take the issue anyway.

Related issues are often filed together, so an untaken issue can still collide
with work in progress. For each other window holding an issue, read that
issue's title and body, and list the files the window has changed:

```bash
git -C <path> diff --name-only <default_branch>...HEAD
git -C <path> status --porcelain
```

Open pull or merge requests count the same way: their linked issues, title and
body, and changed files.

A candidate conflicts when it points at the same code as work in progress:
it names the same files, commands, or component as that work's issue or
changed files; one issue references the other (`#n`, related to, blocked by,
same parent), or the forge's dependency links show it blocked by an
open issue (on Gitea, `issue_read` `get_blocked_by`; a blocked issue is
not ready to take); or the two are pieces of one split-up change. Judge from the issue
text and those file lists only; do not read the repo's source to work out what
the candidate would touch.

- **Clearly conflicts:** skip it as if taken.
- **Clearly separate:** keep it.
- **Can't tell:** do not guess either way. Never recommend it first (step 5);
  show it as option 2 or 3 with its flag, or name it in the Reasoning, and say
  which window or pull request it might collide with and why it is unclear.

Walk down the ordered list, then down the groups, and take the first issue that
is neither taken nor conflicting. Skipping many issues is fine; recommending
one that collides with work in progress is not. If none is left, say so and
stop. Name every issue you skipped, the window, pull request, or branch that
has it or that it would collide with, and why, so the user can see why the
first one was passed over.

Do not label this window yet. A recommendation is not a claim: the window
takes an issue only once the user says go (step 5).

## 5. Show it and wait

Read the three issues you will show fully (body and comments):

| Tool | Read one |
|---|---|
| `gh` | `gh issue view <n> -R [host/]owner/repo --comments` |
| `gt` | `gt issue view <n> --host <host> -R owner/repo --comments` |
| `glab` | `glab issue view <n> -R owner/repo --comments` |
| `gitea` MCP | the issue read tool |

Answer in plain sentences, in two sections separated by a horizontal rule:

```markdown
### Next issue · <owner/repo>

**1. #n Title** (recommended) · <URL> · opened <age>

<Two or three sentences on what the issue asks for, from its own text.>

**2. #n Title** · <URL> · opened <age>

<Two or three sentences on what the issue asks for.>

**3. #n Title** · <URL> · opened <age>

<Two or three sentences on what the issue asks for.>

<Ask whether to start on 1, or on 2 or 3.>

---

### Reasoning

<how many open issues were listed, from #lowest to #highest; the priority group it came from and how many issues that group has; the
order you judged within that group and what it rests on; every issue skipped, with the
window, pull request, or branch that has it or that it would collide with, and
why; any possible conflict you could not settle; any local branch carrying an
issue number with no window>
```

Start with the heading line exactly as shown: no other title, greeting, or
comment before or after it. Progress notes while you work stay out of the
answer.

Step 3 ordered the issues before you read them in full. Keep that order for
the issues step 4 does not skip unless their full text gives a concrete reason
to change it: one blocks or must land before another,
or one cannot start until the user makes a decision another does not need. An
issue further down that explicitly blocks a leading one may go first. Item 1 is
your recommendation and never carries a conflict flag: when the leading issue
has a possible conflict, recommend the next one that has none. Whenever your
order differs from step 3's, the Reasoning says so and why. Show fewer
items when fewer than three are left. Write the items as bold-numbered
paragraphs, not a Markdown list: the terminal drops the blank line between list
items, so each summary runs into the next title.

Flag any option with a possible conflict by putting `\*` right before its
number (`**2. \*#89 Title**`): a conflict step 4 could not settle, or overlap
with another of the shown options. Escape it, or the terminal reads it as
emphasis. The Reasoning says what each flag is about.

If an issue is thin (no reproduction, no clear scope or done condition), say
so in its summary; do not fill the gaps yet.

Summarize what each issue says, not what you think is wrong. Do not open source
files, run commands against the project, or speculate about causes or fixes,
even when the issue is a bug whose cause looks obvious. Investigation starts
only after the user says go.

After asking, stop. Do not label the window, assign
the issue, relabel it, comment, or change files until the user says go.

When the user says go on an issue (this one or another they name), claim it:

1. Run `wto ls --json` again. If another window's label or branch now carries
   that number, it was claimed while you waited: say which window has it and
   offer the next untaken issue instead. If a window took up a new issue while
   you waited, run the conflict check from step 4 against it too.
2. Otherwise label this window so other windows skip it:

   ```bash
   wto title "#<n> <few words of the title>"
   ```

Then go straight on to step 6. The go covers it; do not ask again.

## 6. Check it is still a problem, then recommend

This step reads and runs; it does not edit files, create the branch, or touch
the tracker.

Treat the issue as a lead, not a spec. Issues are often filed in a hurry in the
middle of other work: the text may be a guess, describe a symptom rather than
the cause, miss steps or scope, or rest on code that has since changed.

- **Context:** find what was going on when it was filed: commits, branches,
  and pull requests around its creation time (`git log --since --until`), and
  any issue, commit, or file it names.
- **Claims:** check each one against the current code; say which held up,
  which did not, and which you could not check.
- **Proposals:** a fix or set of options in the issue is a quick first take,
  not the menu. Weigh each against what you found, and add a better one when
  the evidence points to it.
- **Gaps:** look for what it leaves out: other places with the same problem,
  how to reproduce it, and what done looks like.

1. **Already fixed?** Before digging into the problem, look for a fix that
   already landed:
   - the issue's state and comments (closed while you waited, "fixed in …")
   - pull or merge requests that reference it: `gh issue view <n> --json
     closedByPullRequestsReferences`; elsewhere, search PRs/MRs in any state
     for `#<n>`
   - commits: `git fetch`, then `git log --oneline <remote>/<default> --grep
     '#<n>'`, and commits since the issue was opened that touch what it names
     (`--since <created> -- <paths>`)
   - the current code on the default branch: does what the issue describes
     still exist?
2. **Still a problem?** Confirm it on the current code. Reproduce it only when
   that is cheap and harmless (nothing that changes the system, the tracker,
   or remote state); otherwise trace it in the code. Make no assumptions:
   every claim cites evidence (a `file:line`, a command and its output, or a
   quote from the issue). Say what you could not confirm instead of guessing.
   Where the issue is unclear about what is wanted, that is a question for the
   user, not something to decide.

Answer in plain sentences, in this layout:

```markdown
### #n Title · <owner/repo>

**Status:** <already fixed, partly fixed, still a problem, or can't tell>.
<One or two sentences with the key evidence.>

**Options:**
1. <a plain name, what it does, and what it costs>
2. <...>

**Recommendation:** <which option or what you would do, and why; the files or
areas it touches, and how it would be verified.>

**Open questions:**
1. <only what the user must decide or the issue leaves unclear>

<Ask whether to go ahead with the recommendation.>

---

### What I found

<the context the issue was filed in; each claim it makes and whether it held
up, with evidence (a file:line, a command and its output, or a quote from the
issue); what it left out; anything not confirmed, labeled so>

### Draft for the tracker

<the closing comment if it is already fixed, or the updated issue body if the
issue was thin or wrong>
```

Start with the heading line exactly as shown. Leave out **Options** when there
is only one sensible way forward, and **Open questions** and **Draft for the
tracker** when there is nothing for them. Never point at the issue by its own
labels ("option A", "the issue's example") without saying what they are. If it
is already fixed, recommend closing it. Never post the draft or close the issue
yourself.

Then stop for a go on the recommendation. From there the work follows the
project's normal rules, including branch naming for the issue number.
