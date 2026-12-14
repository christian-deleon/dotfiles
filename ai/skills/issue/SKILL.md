---
name: issue
description: File an issue in the current repo's tracker (GitHub, Gitea, GitLab), or in the user's dotfiles repo from any project, from the conversation. Use for /issue, 'make an issue for this', 'track this for later', 'split this into issues', or 'file this for my dotfiles'. Uses the forge's CLI. Checks for duplicates; drafts first unless the project profile says direct.
argument-hint: "[what to track | split: <effort>] (empty = from context)"
user-invocable: true
---

# /issue — capture work as an issue in this repo's tracker

The user is mid-conversation and wants something parked: an unrelated bug that
surfaced, an effort that turned out too large for this session, or a big effort
to break into trackable pieces. The job is to turn that context into a
self-contained issue a future session (or the user, weeks later) can pick up
cold, and file it in **the tracker the repo already uses**, through the tool
whose credentials are already set up.

The most common failure is reaching for the HTTP API (curl plus a token) or
asking the user for credentials. Don't: the user has a CLI logged in for every
forge they use. A second failure is an issue that only makes sense with this
chat open ("fix the thing we discussed"). A third is filing against the wrong
remote — a fork's `origin` instead of `upstream`, or a mirror.

## 1. Find the forge and repo

```bash
git remote -v
```

- Use `origin` by default. If there is also an `upstream` (or several remotes on
  different hosts) and it's unclear where issues belong, ask — one question.
- Parse host and `owner/repo` (GitLab may nest: `group/subgroup/repo`) from the URL (SSH `git@host:owner/repo.git`,
  `ssh://git@host:port/owner/repo.git`, or HTTPS).
- No remote → stop and say so. Don't create the repo.

**Dotfiles issues** (global rules, skills, agents, hooks, MCP, shell or desktop
config — see the always-on `global-agent-context` rule) go to the dotfiles repo, not
the current one: read the remote with `git -C ~/.dotfiles remote -v` and carry
on from step 2 with that repo. It is public, so step 6 always shows the draft,
and the title, body and labels are sanitized and generalized: nothing that
names or describes the project this session is in, and no code, config, logs
or text copied from it. Invent a generic example where one helps. The same
goes for the terms used to search for duplicates.

## 2. Pick the tool

Match the host against what's installed and logged in. Check, don't assume — a
self-hosted host name tells you nothing until a CLI claims it.

| Forge | Detect | Tool |
|---|---|---|
| GitHub (github.com or Enterprise) | host is `github.com`, or listed in `gh auth status` | `gh` |
| Gitea / Forgejo | `gt auth status --host <host>` shows an account | `gitea` MCP server if this session has it (per the `gitea-mcp` skill), else `gt` |
| GitLab (gitlab.com or self-hosted) | host is `gitlab.com`, or listed in `glab auth status` | `glab` |

If no CLI claims the host, stop and tell the user which CLI to install or log
into (`gh auth login`, `gt auth login --host <host>`, `glab auth login --hostname <host>`).
Do not fall back to raw API calls or go looking for tokens. If the Gitea host
doesn't respond, follow the `gitea-mcp` skill (likely a VPN/Netbird disconnect —
tell the user, don't retry).

## 3. Read the repo's conventions (read-only)

- **Issue templates:** `.github/ISSUE_TEMPLATE/`, `.gitea/ISSUE_TEMPLATE/`,
  `.gitlab/issue_templates/`. If one fits, follow its sections.
- **Labels:** list existing labels and use only ones that clearly fit. Where
  the project uses scoped labels (`type/`, `area/`, `priority/`), give the issue
  one `type/` and the `area/` it belongs to. Never create labels.
- **Priority labels:** list them with their descriptions; the descriptions are
  the repo's definition of each level. Choose one by the rules in
  [Choosing a priority](#choosing-a-priority).
- **Assignee:** only when the project profile's `Issues:` line says who takes
  an issue of this kind (for example the owner's own work, assigned to them).

| Tool | Labels |
|---|---|
| `gh` | `gh label list -R owner/repo` |
| `gt` | `gt label list --host <host> -R owner/repo` |
| `glab` | `glab label list -R owner/repo` |

## 4. Check for an existing issue

Before drafting anything new, search the tracker — open **and** closed. One
keyword search misses rewordings, so run several: the distinctive nouns, the
file or component name, and the exact error text if there is one. Open the
best few hits and read their bodies, not just titles. For a split, check each
piece as well as the overall effort.

| Tool | Search (all states) | Read one |
|---|---|---|
| `gh` | `gh issue list -R owner/repo --state all --search "<terms>"` | `gh issue view <n> -R owner/repo --comments` |
| `gt` | `gt issue list --host <host> -R owner/repo --state all --search "<terms>"` | `gt issue view <n> --host <host> -R owner/repo --comments` |
| `glab` | `glab issue list -R owner/repo --all --search "<terms>"` | `glab issue view <n> -R owner/repo --comments` |
| `gitea` MCP | the issue search / list tools | the issue read tool |

Classify what you find:

| Finding | Meaning | Action |
|---|---|---|
| **Duplicate** | An **open** issue about the same problem or goal — fixing one would close the other | Don't file a new one. Update the existing issue (below); no need to ask which. |
| **Similar** | Overlapping but not the same: same area with a different symptom, a broader or narrower scope, or a **closed** issue about the same thing | Show it and ask: update that issue (or reopen it, if closed) or file a new one? A new one should link the related issue. |
| **Nothing close** | — | Draft a new issue. |

When unsure whether it's a duplicate or merely similar, treat it as similar
and ask.

**Updating** means adding a comment with what this conversation adds — new
findings, a fresh reproduction, file locations, a changed scope. Don't rewrite
the existing body. If the existing issue already covers everything, add
nothing; just tell the user it's already tracked and give the link.

## 5. Draft

An issue records what this conversation established: what the user said, and
what was checked (a `file:line`, a command and what it showed). Nothing else.
The usual failure is filling a layout: open questions, limits, approaches,
causes or steps that nobody raised, written because a template had a place for
them. Leave that section out instead. Write for a reader with no access to
this conversation, so every fact the issue states stands on its own.

Length follows the evidence, with no minimum and no maximum: a few lines for a
problem just noticed, the full evidence for one the session dug into.

Issues aren't only problems. Decide the type first — **bug**, **feature**,
**task** (refactor, cleanup, upgrade, docs), or **tracking** (parent of a
split) — then read [templates.md](templates.md) for its title shape, label,
and the sections it may use. A repo's own template from step 3 wins. Ask the
user only when the issue would be unclear without the answer, never to
complete a section.

Titles are specific, never "Auth issue" or "Improvements".

Never include secrets, tokens, internal hostnames from other projects, or
pasted chat transcript. On a public repo, also leave out anything the user
treated as private in the conversation.

**Splitting a large effort:** draft one parent (tracking) issue with the goal
and a checklist, plus one child issue per piece. Each child must stand alone
and have its dependencies recorded as links (step 7). Cut in merge order, not
by file: each piece, once merged, leaves the default branch working even if the
next never lands. A piece that only works alongside a later one joins that
issue or moves after it. Don't invent pieces the conversation didn't support.

For an update to an existing issue, draft only the comment: what's new since
the issue was written, in the style of a "What we know" section.

### Choosing a priority

Priority decides what gets worked on next (`/next-issue` picks by it), so a
wrong level misdirects real work. It is a judgment to argue from evidence, never
a default. Skip this only when the repo has no priority labels.

Weigh, in this order:

1. **Severity.** Who is affected and how badly: data loss, security, a broken
   install or core workflow, or a cosmetic or rare-path problem. Is there a
   workaround? Use what the session established, not your own adjectives.
2. **Fit with the project's goals.** Read what the project says it is for
   (README, `AGENTS.md`, roadmap, open milestones) and what the user said in
   this conversation. Work on the project's core purpose outranks a side
   feature of equal severity.
3. **Place in the backlog.** Priority is relative. Look at a few open issues at
   each level and set this one where it belongs among them. Recent commits and
   open milestones show the current focus, which counts as goal evidence. Being
   recent is not a reason on its own.
4. **Dependencies.** An issue that blocks another gets at least that issue's
   priority.

Guard against the usual biases:

- **Salience.** The issue in front of you feels urgent because the session is
  about it. Compare it with the backlog before you rank it above that backlog.
- **The middle.** Do not choose medium or normal because it feels safe. It needs
  the same reasons as any other level.
- **Inflation.** The top level (critical, P0) is for what the repo's own
  description says: broken now, needs work now. A bug alone does not qualify.

In the draft, give the level with a one-line reason built from the points above.
If the evidence does not settle the level (for example, between two levels with
nothing to choose between them), ask the user one question with your lean,
even on a direct project. Leaving the issue unlabeled ranks it last, which is
also a choice. For a split, set each child's level on its own merits. When
updating an existing issue, do not change its priority. If the new findings
change its severity, propose the new level in the draft.

## 6. Show the draft and wait — unless the project says direct

Whether the user reviews drafts depends on the project. Read its project
profile with `wto profile` (exit 1 means there is none):

| Profile | Do |
|---|---|
| `Issue drafts: direct` (personal private projects) | File without waiting, then report what you filed (step 8). |
| `Issue drafts: review`, `Kind: work` or `Kind: public` | Show the draft and wait. |
| No profile, or anything unclear | Show the draft and wait. |

Even on a direct project, show the draft first when this conversation touched
anything private or the issue reaches beyond what the user asked for.

When reviewing, present before writing anything to the tracker; this covers
updates as well as new issues:

- Target: forge, `owner/repo`, tool
- New issue: title, labels (with the priority reason), full body
- Update: the existing issue's number, title and link, then the comment
- For a split: the parent plus each child, in order, marking any piece that
  updates an existing issue instead

Write nothing until the user explicitly approves the draft as shown. A
requested change is not approval, however small: apply it, show the revised
draft, and wait again. Their approval authorizes exactly what was shown. On a
direct project, filing authorizes exactly the issue you drafted; a split still
gets shown first.

## 7. Create or update

Write each body to a temp file outside the repo (the session's scratch
directory if it has one) and pass it by file — no shell-quoting of Markdown.

| Tool | Create |
|---|---|
| `gh` | `gh issue create -R owner/repo --title "<t>" --body-file <f> [--label a,b] [--assignee u]` |
| `gt` | `gt issue create --host <host> -R owner/repo --title "<t>" --body-file <f> [--label a,b] [--assignee u]` |
| `glab` | `glab issue create -R owner/repo --title "<t>" --description-file <f> [--label a,b] [--assignee u] --yes` |
| `gitea` MCP | the issue write tool's create method, with owner, repo, title, body (and assignees) |

| Tool | Comment on an existing issue |
|---|---|
| `gh` | `gh issue comment <n> -R owner/repo --body-file <f>` |
| `gt` | `gt issue comment <n> --host <host> -R owner/repo --body-file <f>` |
| `glab` | `glab issue note <n> -R owner/repo -m "$(cat <f>)"` |
| `gitea` MCP | the issue write tool's comment method |

Reopening a closed issue is a separate action — do it only if the user chose
"reopen" in step 4.

For a split: create the parent first, then each child with `Part of #<parent>`
in its body, then update the parent's checklist to link the children
(`- [ ] #12 …`).

**Dependencies are a forge feature, not prose.** When one issue must be done
before another, record it with the forge's dependency link — and mention it in
the body only as an addition, never instead of it. A "depends on #12" sentence
alone is a failure: the forge can't show or enforce it.

| Tool | Record "A is blocked by B" |
|---|---|
| `gitea` MCP | issue write tool, `add_dependency` with `dependency_type: blocked_by`, `issue_number` A, `related_issue_number` B (`related_owner`/`related_repo` for another repo) |
| `gh` | `gh issue create --blocked-by <n>` at creation; for existing issues, check `gh issue edit --help` |
| `github` MCP | its issue and sub-issue write tools |
| `glab`, `gt` | check `--help` for a link or dependency command; if there is none, use the prose reference and say so in the report |

Do it for every dependency the draft names, in a split or not, and list them in
the draft you show in step 6.

Check each CLI's `--help` if a flag is rejected; versions drift.

## 8. Report

Give the user each issue's number and URL, saying which were created and
which were updated. If anything failed partway through a
split, say exactly which issues exist and which don't. Then return to whatever
the conversation was doing before — filing the issue is a side trip, not a
change of task.
