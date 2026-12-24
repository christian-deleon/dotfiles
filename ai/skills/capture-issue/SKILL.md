---
name: capture-issue
description: "Capture work from the conversation into the repo's tracker (GitHub, Gitea, GitLab) or the dotfiles repo: file one issue, update or supersede an existing one, or plan dependent issues and milestones. Use for /capture-issue, 'create an issue', 'track this for later', 'split this into issues', or 'file this for my dotfiles'."
argument-hint: "[what to capture | #n to update | split/milestone plan] (empty = from context)"
user-invocable: true
---

# /capture-issue — persist session understanding into the tracker

The user wants something from this conversation captured in the tracker: a side
bug noticed in passing, the conclusions of a deep architectural session, an
update to an open issue whose premises changed, or a multi-issue / milestone
plan. The job is to turn that context into durable, self-contained tracker state
that a future session can pick up cold without losing hard-won decisions or
inheriting invented requirements.

The most common failures are:
1. **Lossy compression + premature code recipes:** shrinking a rich design
   discussion into two terse paragraphs while padding Feature issues with
   `file:line` paths and step-by-step edit scripts that go stale.
2. **Silent requirement drift:** recording an agent's unconfirmed suggestion or
   an incidental limit of today's code as a settled requirement.
3. **Wall-of-text draft dumps:** pasting 5–20 full issue bodies into one chat
   reply, which is unreadable to scroll and forces output-token compression on
   every issue.
4. **Patching contradicted issues by comment:** leaving an invalidated body at
   the top of an open issue and burying a conflicting update in a comment below.
5. **Wrong tool or remote:** reaching for `curl`/tokens instead of the logged-in
   forge CLI/MCP, or filing on a fork `origin` instead of `upstream`.

## 1. Find the forge, repo and tool

Follow [forges.md](forges.md).

## 2. Route global agent or machine setup issues to dotfiles

Issues about global rules, skills, subagents, hooks, MCP, shell, or desktop
setup (see the `agent-context` rule) belong in the dotfiles repo, not the
current project: inspect `git -C ~/.dotfiles remote -v` and target that repo.
The dotfiles repo is public, so always review drafts first (step 7) and sanitize
titles, bodies, labels, and duplicate-search terms: include no project names,
hosts, paths, code, logs, or copied text from the current repo. Use an invented
generic example when one helps.

## 3. Read the repo's conventions (read-only)

- **Issue templates** (`.github/ISSUE_TEMPLATE/`, `.gitea/ISSUE_TEMPLATE/`,
  `.gitlab/issue_templates/`): follow a fitting repo template when one exists.
- **Labels:** list existing labels with descriptions ([forges.md](forges.md)).
  Use only labels that clearly fit (`type/`, `area/`, `priority/` where scoped).
  Never create labels, and never apply a `status/` label. Resolved is closed;
  a wait on another issue is a native `blocked_by` link.
- **Milestones:** when filing multiple related issues or working in a repo with
  active milestones, list open milestones so you match existing ones before
  proposing new ones.
- **Assignee:** set only when `dot project profile` (`Issues:` line) names who
  takes work of this kind, or when the user asks.

## 4. Check existing issues and milestone assumptions

Search open **and** closed issues before drafting ([forges.md](forges.md), fully
paginated). Run multiple searches — distinctive nouns, component/module names,
and exact error strings — and read the bodies and comments of the closest hits,
not titles alone. When planning multiple issues or adding to a milestone, also
read the open issues in that milestone or area to catch conflicting assumptions.

A conflict need not share the new issue's topic. Also search for open issues that
would change the same components, files, interfaces or data, and for earlier ones
that rest on something the new issue changes. Keywords miss the same design in
different words, so where recall is on (`tools`) run `dot recall search -c
tickets "<component or decision>"` for each, adding `-p <project>` when the issue
goes to another project.

| Finding | Action |
|---|---|
| **Duplicate (compatible)** — open issue for the same goal whose premises still hold | Do not create a second issue. Add a comment only if this session brings compatible new evidence (another reproduction, narrowed root cause); if nothing is new, report the link and stop. |
| **Contradicted / superseded open issue** — open issue, on any topic, whose body or assumptions conflict with newer user decisions | **Never** append a contradicting comment under a stale body. Propose either **rewriting the body** to reflect current truth (with a short comment noting what changed and why) or **superseding it** with a clean issue and closing the old one with a link. |
| **Overlapping changes** — open issue with a different goal that touches the same component, interface or data | Say what overlaps and which should land first: propose a `blocked_by` link, or one issue when neither can land without the other. Name the overlap in the new issue. |
| **Replaced decision in a closed issue** — a newer user decision changes what it settled | Name it in the new issue (`replaces the approach in #n`) and leave a short comment on the closed one linking forward. |
| **Similar or closed** — overlapping scope, related symptom, or closed issue for the same thing | Surface it and ask whether to update/reopen it or file a new issue linking it. |
| **Nothing close** | Draft new issue(s). |

When unsure between duplicate and similar, treat as similar and ask.

Every older open issue that conflicts, overlaps or looks stale gets a decision
before the new one is filed: keep it (linked where they overlap), rewrite it,
replace it with the new one, or close it as no longer wanted. The user decides.
List each with what it wants, how it collides and your recommendation, whatever
`Issue drafts` says, and never close one unasked.

## 5. Choose the right scale and order

Follow [templates.md](templates.md) for grouping scale:

- **Single issue:** one issue.
- **Handful of related issues (typically 2–4):** standalone issues ordered with
  native forge `blocked_by` dependencies. Do **not** invent a milestone or a
  wrapper tracking checklist issue unless the user asks or an existing milestone
  already covers the effort.
- **Large, complex, or multi-phase effort:** group into **one Milestone** or
  **multiple phased Milestones** (with each milestone's goal and settled
  invariants in its description) plus standalone issues wired with native
  `blocked_by` links.

Whenever capturing multiple issues:
- **Order foundational-first:** contracts, data/state rules, and shared
  primitives come *before* the pipelines, UI, migrations, or experiments that
  depend on them, so earlier issues never build throwaway scaffolding a later
  issue has to rip out.
- **Cut in merge-safe slices:** every issue, once merged, leaves the default
  branch working even if downstream issues wait. A slice that cannot stand on
  its own joins the issue it needs or moves after it.
- **Every issue stands alone:** never write thin one-liner child issues that
  assume the reader read sibling tickets or this chat. Each issue carries the
  context, reasoning, and guardrails needed to execute its piece without
  breaking the wider design.

## 6. Draft with full reasoning fidelity and zero invention

Choose each issue's type (**Bug**, **Feature**, **Task**, or **Experiment**) and
follow [templates.md](templates.md) for its plain-sentence title and sections.

Apply four strict truth guardrails (building on `facts-first`):

1. **Preserve the why, proportional to the session:** capture motivating
   examples, trade-offs, rejected shortcuts (and *why* they fail), and
   guardrails established in the conversation. Never compress a deep session's
   reasoning into generic bullets, and never pad a two-minute side bug into an
   essay.
2. **Agent-suggested ≠ user-decided:** examples, defaults, mechanisms, or scope
   cuts floated by the agent in chat are **not** requirements unless the user
   explicitly confirmed that specific point.
3. **Current code ≠ target requirement:** never turn incidental limitations or
   quirks of today's code into constraints of a new Feature unless the user
   explicitly asked to keep them.
4. **Open stays open, unraised stays out:** when the user says to keep options A
   and B open or decide later, record that open boundary explicitly in
   `## Open questions` rather than picking one or dropping it. Never invent open
   questions, risks, out-of-scope lists, or implementation recipes nobody
   raised.

Never include secrets, tokens, private hostnames from other projects, or raw
chat transcripts (`boundaries`).

### Choosing a priority

Skip only when the repo has no priority labels. Priority drives `/next-issue`,
so argue it from evidence, never by defaulting to medium:

1. **Severity:** who is affected, how badly, and whether a workaround exists.
2. **Goal fit:** core purpose (`README`, `AGENTS.md`, active milestones, user's
   stated focus) outranks side work of equal severity.
3. **Backlog placement:** compare against a few open issues at each level;
   recency alone is not urgency. Top tier (`critical` / `P0`) means broken now.
4. **Dependencies:** an issue blocking another gets at least the blocked issue's
   priority.

Give a one-line priority reason per issue. If two levels tie with no evidence to
separate them, ask the user with your lean. When commenting on an existing
issue, keep its priority unless new evidence changed its severity (then propose
the change).

## 7. Review without wall-of-text dumps

Check `dot project profile` (`Issue drafts: direct` vs `Issue drafts: review`,
`Kind: work`, `Kind: public`, or no profile):

| Scope | `Issue drafts: direct` (personal private) | `Issue drafts: review`, `work`, `public`, dotfiles, or no profile |
|---|---|---|
| **1–2 new issues or compatible comments** (within what the user asked, nothing private) | Write bodies to temp files and file immediately (step 8), then report. | Show target (`owner/repo`, tool), title, labels (with priority reason), milestone/dependencies, and full body inline in chat; wait for explicit approval. |
| **Rewriting or superseding/closing an existing open issue** | Show the proposed action and new body (inline for 1–2; scratch files for 3+) and wait. | Show and wait. |
| **3+ issues, milestone plans, or batch modifications** | **Never print 3+ full bodies in chat.** If how to slice/order the work involved judgment, show **only the compact plan** below and wait for a quick go (skip straight to step 8 if the user already specified the exact breakdown). Then write each full uncompressed body via its own temp file directly to the tracker. | **Never print 3+ full bodies in chat.** Step A: show **only the compact plan** in chat and wait for approval on the structure (or write scratch files alongside if the split is already settled). Step B: write each full uncompressed body one file at a time to `"$(dot project dir 2>/dev/null \|\| mktemp -d)/issue-drafts/<nn>-<slug>.md"` and list the paths in chat so the user can inspect any file in their editor, ask to view specific ones inline, or approve posting. |

**Compact plan format** (fits on one screen even for large batches):
- Target (`owner/repo`, tool) and Milestone(s) to create or use (with their
  1–2 sentence goal description).
- Ordered list, foundational-first:
  `1. [create | rewrite #n | comment #n | close #n] Title · <labels> · [blocked by …]`
  followed by 1–2 sentences on what decision/goal it captures.
- Any conflict or overlap with existing open issues.

When waiting for approval, write nothing to the tracker yet. Any requested edit
is not approval: update the plan or draft file(s), show what changed, and wait
again.

## 8. Write to the tracker

Follow [forges.md](forges.md), writing one full uncompressed temp/draft file per
issue so no issue gets truncated by single-message output limits:

1. Create any new Milestones first so issues can attach on creation.
2. Create foundational issues before the issues they block so real issue numbers
   exist for native `blocked_by` links.
3. Record **every** dependency with the forge's native `blocked_by` feature
   ([forges.md](forges.md)); mention `#<n>` in prose only as an addition, never
   instead of the native link.
4. When rewriting a contradicted issue body, update the body via `--body-file` /
   `update` and leave a short comment stating what changed and why. When
   superseding, create the replacement first, then close the superseded issue
   with a comment linking the new number.
5. Remove temporary draft files once everything succeeds.

## 9. Report

List each issue's number, title, action (`created`, `rewrote body`, `commented`,
`closed as superseded by #m`), milestone, dependency links, and URL. If a batch
failed partway through, report exactly what was written and what remains. Name
the conflicting or overlapping issues found, or say none were. Then
return to what the conversation was doing before.
