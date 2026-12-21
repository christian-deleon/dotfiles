---
name: triage-issues
description: "Audit and reconcile a project's open issues and milestones (GitHub, Gitea, GitLab): spot already-landed or obsolete tickets, cross-issue contradictions, poisoned bodies, missing native blocked-by dependencies, and milestone or priority drift, then apply approved fixes. Use for /triage-issues or 'triage the issues'."
argument-hint: "[milestone, area, or topic] (empty = whole tracker)"
user-invocable: true
---

# /triage-issues — audit and reconcile the tracker

Over multiple sessions a tracker drifts: shipped work stays open, architectural
pivots invalidate older open issues, comments contradict original bodies, and
pieces sit out of build order or lack native dependency links. `/triage-issues`
audits the open backlog (whole repo, or scoped by `$ARGUMENTS` to a milestone,
area, or topic), presents a compact reconciliation plan, and applies **only**
what the user approves.

The most common failures are:
1. Auditing a truncated first page instead of paging every open issue.
2. Judging from issue titles alone without reading bodies, comments, and current
   code.
3. Mutating labels, milestones, bodies, or issue state before the user approves
   the plan.
4. Dumping 10+ rewritten issue bodies into chat instead of showing a compact
   action plan first.

## 1. Gather tracker and repo state (read-only)

Follow [../capture-issue/forges.md](../capture-issue/forges.md) with full
pagination on every list call:

1. **Labels & milestones:** list all labels (with descriptions) and all open
   milestones (with descriptions and open/closed counts). On personal or public
   projects (check `dot project profile`), also keep
   [../onboard/labels.md](../onboard/labels.md) in mind; on `Kind: work`
   projects, never propose creating, renaming, or deleting repo labels.
2. **Open issues:** collect **every** open issue (or every open issue matching
   the `$ARGUMENTS` scope, plus any open issues they reference or depend on).
   Record total open count and `#lowest` to `#highest` seen.
3. **Full text & native dependencies:** read bodies, comments, and native
   `blocked_by` / `blocking` links across the scoped set. When many issues are
   open, delegate parallel read-only batches (reading bodies/comments and
   checking git/code state) to subagents (`tools` rule) rather than skimming
   titles.
4. **Repo reality:** check recent commits (`git log --oneline -n 100`), open
   pull/merge requests, active worktrees (`dot wt ls --json` when available),
   and targeted code paths referenced by suspect issues.

## 2. Audit across five checks

Evaluate every issue in scope against the codebase and its sibling issues:

1. **Obsolete or already landed:**
   - Was the bug fixed or feature built on the default branch (or in an open
     PR/MR)?
   - Did a later architectural change remove the component or make the ticket
     moot?
2. **Contradictions, duplicates and poisoned bodies:**
   - Do two open issues solve the same problem or assume incompatible designs?
   - Does an issue have later comments that contradict or supersede its top-level
     body (leaving a trap for the next agent that reads the body first)?
   - Did premature `file:line` recipes or unconfirmed assumptions go stale
     against current code?
3. **Foundational order and native dependencies:**
   - Are foundational pieces (contracts, schemas, state/data rules, shared
     primitives) ordered *before* the pipelines, consumers, or experiments that
     depend on them?
   - Are dependencies wired with native forge `blocked_by` links
     ([../capture-issue/forges.md](../capture-issue/forges.md)), or stranded only
     as prose (`"depends on #12"`)? Are any links stale or inverted?
4. **Milestone coherence:**
   - Do milestones separate phases cleanly (for example foundation vs.
     downstream work) instead of mixing unrelated goals?
   - Does each milestone's description still match settled decisions?
   - Are there large multi-issue efforts missing a milestone, or tiny 2-issue
     clusters weighed down by an unnecessary milestone or wrapper tracking
     issue?
5. **Titles, labels and priority rank:**
   - Do titles follow plain sentence-case conventions without `feat:` or
     `component:` prefixes ([../capture-issue/templates.md](../capture-issue/templates.md))?
   - Are `type/` and `area/` labels applied where clear?
   - Propose deleting any `status/` label, even when issues still carry it.
     Do not rename it or file a replacement.
   - Are priorities coherent relative to each other (severity, goal fit, and the
     rule that an issue blocking another carries at least the blocked issue's
     priority)?

## 3. Show a compact reconciliation plan and wait

Write nothing to the tracker yet. Lead with a brief summary: how many open
issues were audited (`#lowest` to `#highest`), which milestones were checked,
and the overall state (if everything is already clean and coherent, say so in a
couple of sentences and stop).

Group proposed changes by action so the user can approve all, approve by group,
or adjust individual items:

- **Close (already landed or obsolete):** `#n Title` — 1-line evidence (commit
  SHA, merged PR, or code path checked).
- **Consolidate, supersede or rewrite contradicted bodies:** which `#n` to
  merge, close-as-superseded, or rewrite, and *why* (for example which two
  issues conflicted, or how comments invalidated `#n`'s body).
- **Wire or fix dependencies & milestones:** exact `A blocked_by B` links to add
  or remove, milestone assignments/descriptions to update, ordered
  foundational-first.
- **Adjust labels, priorities or titles:** `#n` current → proposed, with a
  1-line reason.

**No wall-of-text body dumps:**
- For 1–2 body rewrites, you may show the proposed body inline.
- For 3+ body rewrites, summarize each rewrite in 1–2 sentences in the plan;
  once the user approves the plan (or asks to inspect drafts), write full
  uncompressed bodies one file at a time to
  `"$(dot project dir 2>/dev/null || mktemp -d)/triage-drafts/<nn>-issue-<n>.md"`
  and list the paths so the user can review in their editor or ask to view
  specific ones inline before posting.

Wait for explicit approval. Any requested change to the plan updates the plan
and waits again.

## 4. Apply approved changes and report

Execute **only** the approved items via
[../capture-issue/forges.md](../capture-issue/forges.md):

- Close obsolete/landed issues with a brief comment citing the commit, PR, or
  reason.
- Rewrite approved bodies from individual temp/draft files (preserving full
  decision context per [../capture-issue/templates.md](../capture-issue/templates.md))
  and leave a short comment noting what was reconciled.
- Add or remove native `blocked_by` links, milestone assignments, titles, and
  labels.
- Clean up temporary draft files once finished.

Report concisely what changed (closed, rewritten, linked, relabeled/re-milestoned)
with issue numbers and URLs, plus anything skipped or failed.
