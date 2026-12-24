---
name: next-issue
description: "Pick the next issue to work on in this session — from the priority queue when given no context, or filtered by topic, milestone, effort, or #number when context is given — skipping blocked or in-progress work, then dig into the chosen issue and codebase to align before coding. Use for /next-issue, 'what should I work on', or 'pick an issue'."
argument-hint: "[#number | topic, milestone, or filter] (empty = from priority queue)"
user-invocable: true
---

# /next-issue — pick the right issue, then orient before coding

The user is starting (or continuing) a session and wants the next issue to work
on. Two ways this runs:

- **Queue mode (no context given):** rank open, unblocked issues by priority and
  judgment, skipping anything another session or open pull/merge request already
  owns or collides with.
- **Context-steered mode (`$ARGUMENTS` or conversation context names a
  `#number`, topic, area, milestone, effort size, or follow-up):** apply the
  same blocker and collision checks, filtered and ranked by that context. When
  the user names a single `#number` directly, skip the candidate menu and go
  straight to checking collisions, claiming, and orienting (step 5).

The user reads your messages instead of opening the tracker: every reply must
make sense on its own, with context **before** conclusions, options, or
questions (`talk-like-a-human`).

The most common failures are:
1. Grouping from a truncated issue list instead of paging the whole tracker.
2. Inventing a priority order instead of reading the repo's own labels.
3. Recommending an issue that is `blocked_by` another open ticket or collides
   with another worktree.
4. Forcing every picked issue through a rigid bug-triage template (inventing
   implementation steps on open design issues, or inventing test/verification
   plans on wording edits).
5. Jumping straight into editing files once an issue is picked — or as soon as
   the user answers an orienting question — instead of waiting for an explicit
   go-ahead to build.
6. Asking the user something the issue, its plan or an earlier conversation
   already answers, or reporting old code as a problem when a planned issue
   already replaces it.

## 1. Find the forge and gather tracker state

Follow [../capture-issue/forges.md](../capture-issue/forges.md), including full
pagination on every list call.

During candidate selection (steps 1–4), read tracker metadata and git/worktree
state only — do not read project source files or diagnose code before an issue
is chosen.

1. **Labels:** list all repo labels (`--limit 1000` / paged). Priority labels
   are scoped under `priority` (`priority/high`, `priority: high`, `P1`) unless
   the repo uses another obvious priority prefix:
   - `critical` / `urgent` > `high` > `medium` / `normal` > `low`
   - `p0` > `p1` > `p2` … (lowest number first)
   - No priority labels: treat all open issues as one `"unprioritized"` group
     without creating labels or asking. Ask one question only if priority labels
     exist and their order is genuinely ambiguous.
2. **Open issues & milestones:** list **every** open issue (not pull/merge
   requests) with number, title, creation date, labels, assignees, milestone,
   `blockedBy` (where returned in list JSON), and URL. Note total open count and
   `#lowest` to `#highest` issue numbers seen so any truncation is visible.

## 2. Filter out blocked, taken and colliding work

Always run this check so parallel windows never step on each other:

1. **Blocked:** skip any issue blocked by an open issue via native forge
   dependency links (`blockedBy` on `gh`, `issue_read` `get_blocked_by` on
   `gitea` MCP, GitLab links) or explicit blocker references in its text.
   Do not skip, hide, or deprioritize an issue because of a `status/` label.
   That label goes stale, and a later session then overlooks work that is
   already unblocked or already done. Open or closed, plus the code check in
   step 5, is what says the work is finished.
2. **Taken in another session or branch:**
   - Run `dot wt ls --json` (when `dot` is available) and inspect every other
     worktree, idle ones included. An issue is taken when another worktree's
     `branch` (`fix/142-retry-backoff`) or `session.title` (`#142 retry
     backoff`) carries its number as a whole token (`142`, not `1420`).
   - Check `git branch --list` for an unattached local branch with that number;
     mention it rather than hard-skipping.
   - List open pull/merge requests (`gh pr list`, `gt pr list`, `glab mr list`,
     or `gitea` MCP, fully paginated) and `git ls-remote --heads <remote>`. Skip
     issues referenced by an open PR/MR or remote branch, recording the link and
     last-updated age so the user can spot abandoned work.
3. **Colliding with active work:** for each active sibling worktree or open
   PR/MR, inspect its linked issue title/body and changed files:

   ```bash
   git -C <path> diff --name-only <default_branch>...HEAD
   git -C <path> status --porcelain
   ```

   Judge from issue text and file lists only:
   - **Clearly conflicts** (same files/component, sibling piece of the same
     split, or direct dependency): skip it and note what it collides with.
   - **Uncertain overlap:** keep it out of slot #1, mark its number with `\*`
     (`**2. \*#89 Title**`, escaped so Markdown does not italicize), and state
     what it might touch.

If the user explicitly asked for `#<n>` and it is blocked, taken, or colliding,
stop and tell them what holds or blocks it before claiming.

## 3. Rank candidates

- **With context (`$ARGUMENTS` or chat context):** filter or weight the
  remaining open issues by what the user asked for (topic, subsystem/area,
  milestone, size like `"something quick"`, or continuation of work just
  discussed). Order matches by priority group, foundational order, and judgment.
  Show only genuine matches (1–3; never pad with unrelated tickets).
- **Without context:** take the highest non-empty priority group (unlabeled
  issues form the last `"unprioritized"` group) and order within it by what
  costs most to leave undone, judged from titles, labels, milestones, and bodies:
  1. Broken behavior before new capability or upkeep (read label descriptions
     rather than ranking by label name alone).
  2. Foundational work that unblocks other open issues before leaf work.
  3. Active milestone and core project purpose (`README`, `AGENTS.md`) before
     side work.
  4. Age breaks ties; prefer unassigned issues (if #1 is assigned to someone
     else, note that and offer the next unassigned one).

Read the full body and comments of the 1–3 candidates you will show. Adjust
their relative order if full text reveals an unmarked dependency or an
unresolved user decision blocking one of them.

## 4. Show candidates and wait

Skip this step **only** when the user explicitly named a single `#<n>` that
passed step 2 cleanly — in that case claim it below and go straight to step 5.

Present in natural top-to-bottom order (no `· <owner/repo>` suffix in headings):

```markdown
### Next issue

<One compact paragraph of context first: how many open issues were scanned
(#lowest to #highest), which priority group or context filter drove the pick,
why #1 leads, any higher-ranked issues skipped (with the worktree, PR, branch,
or blocker and its age), any uncertain \* conflict, and any orphan local branch.>

**1. #n Title** (recommended) · <URL> · opened <age>

<Two or three plain sentences on what the issue asks for and why it matters,
from its own text. Say plainly if the issue is thin.>

**2. #n Title** · <URL> · opened <age>

<Two or three plain sentences on what the issue asks for.>
```

Show up to three candidates (fewer when fewer qualify). Format candidates as
bold-numbered paragraphs rather than a Markdown list so terminal renderers keep
blank lines between items. End by asking which one to take, then **stop** — do
not claim the window, inspect source files, or edit anything yet.

Once the user approves an issue (or named `#<n>` up front):
1. Re-check `dot wt ls --json` (when available) to confirm another window did
   not claim `#<n>` while waiting; if one did, say which window has it and offer
   the next candidate.
2. Label this window when the session runs in tmux (`dot project where`):

   ```bash
   dot agent title "#<n> <few words of the title>"
   ```

3. Proceed straight to step 5 unless the user explicitly instructed you to go
   ahead and implement right away.

## 5. Dig in and talk before coding

This step reads and checks only — do not edit files, create a work branch, or
write to the tracker unless the user already told you to go ahead and build.

1. **Check reality against the issue:**
   - Look for commits or PRs/MRs that already landed part or all of `#<n>`
     (`git fetch`, `git log --oneline <remote>/<default> --grep '#<n>'`, recent
     commits touching the area since `createdAt`, `closedByPullRequestsReferences`
     or PR search, and the issue's comments).
   - Where recall is on (`tools`), read the `dot recall issue <n>` brief and open
     the entries that could change, replace or conflict with the issue. Lead the
     brief below with each one and what it means for the work, or say none was
     found.
   - Read the plan the issue belongs to (its milestone description and any map
     issue that names) and the issues it blocks or is blocked by. Note what the
     user already decided and which existing code other issues will replace.
   - Treat the issue as context to verify, not blind truth: check code paths,
     behaviors, or assumptions it mentions against the current tree. Reproduce a
     bug only when safe, local, and fast.
   - When the picked issue is not routine — an uncertain cause, a recurring or
     cross-cutting problem, or a hard-to-undo design choice (`facts-first`) —
     load `think-through` before briefing and fold what it finds into the brief
     below rather than adding a separate report block.

2. **Brief the user top-to-bottom, adapted to what the issue actually is:**

   Start with `### #n Title` (no repo name), then give **context first** (what
   the issue wants and why, so the user never has to open it), followed by
   **what current code, history and planned work show**, and then the **next
   step that fits this kind of issue**:

   - **Already fixed or obsolete:** cite the commit, PR, or current code that
     resolved it, show a short draft closing comment, and ask whether to close
     the issue (never close it unasked).
   - **Bug:** state which claims held up, the verified root cause (or narrowed
     suspects and how to tell them apart, with `file:line` or command evidence),
     and your recommended fix (plus alternatives only when there is a real
     trade-off).
   - **Feature or refactor:** summarize the goal, reasoning, and guardrails from
     the issue, map where it meets the codebase today (noting any drift since it
     was filed or overlap with sibling issues), propose a concrete approach, and
     raise only the choices the user has not already settled.
   - **Open design, architecture discussion, or experiment:** do **not** invent
     a code-change plan — lay out what is already settled vs. open in the record,
     bring in relevant codebase facts you checked, and start the conversation on
     the open decisions (or on how to run the experiment).
   - **Small doc, skill, rule, or config wording edit:** keep it to a few plain
     sentences naming the target file and exact change. **Never** propose tests
     or a verification plan for wording, doc, skill, or rule edits; mention
     verification only when executable code or config has a real check to run.

   If the issue body itself is badly outdated or contradicted by current code,
   note that you can update it via `capture-issue` once aligned.

End by asking whether to go ahead with the recommended direction, along with
any question the record does not answer (`build-it-right`). Having none is
normal. Step 5 stays a read-only conversation across follow-up turns
(`read-the-request`): answering your question or debating an option settles that
point so the user can finish aligning (and switch model or effort if they want)
before giving an explicit go-ahead to build. Once they say go, follow the
project's normal workflow (`git-flow`, `plan-implement-review`).
