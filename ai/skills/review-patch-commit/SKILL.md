---
name: review-patch-commit
description: >-
  Review local uncommitted changes with the `reviewer` subagent, implement
  confirmed findings, then commit. Slash-command only (`/review-patch-commit`).
  Not for full plan-implement-review builds or commit-only.
argument-hint: "[--no-verify]"
disable-model-invocation: true
---

# Review, patch, commit

One run: send the local working tree to the `reviewer` subagent for an unbiased
fresh-eyes review, patch confirmed findings, then commit. This is the wrap-up
pipeline for work already in the tree — not a full `plan-implement-review` build
and not a review-only pass.

Invoking this skill **is** the explicit ask to commit. Do not re-ask.

The most common failure mode is reviewing the diff yourself instead of spawning
the `reviewer` subagent (biasing the review with your own implementation
context), or stopping after the review to ask "should I implement / commit?"
Finish the pipeline unless a phase fails.

## Arguments

| Argument | Effect |
|---|---|
| `--no-verify` | Passed through to the `commit` skill. Same natural-language aliases as that skill (`no-verify`, `skip verify`, `in a hurry`, …). |
| anything else | Reject and stop. This skill only reviews **local uncommitted changes**. |

## Pipeline

Do not copy the `commit` skill body into this file. Read and follow it in
phase 3.

### 1. Review (subagent)

Check `git status --porcelain` first. If the working tree is clean: tell the
user and **stop**. Nothing to review, patch, or commit.

Otherwise spawn the **`reviewer`** subagent (do not pass a model — its
definition sets `job: review`). Give it:

- The current worktree root (`git rev-parse --show-toplevel`)
- The plan file path (`"$(git rev-parse --git-dir)/ai-plan.md"`) if one exists
- Scope: the uncommitted changes (`git diff HEAD` plus untracked files)
- Any project check command or constraint not already in the plan or `AGENTS.md`

Wait for the `reviewer` subagent's report.

### 2. Patch

If the reviewer reports **No findings**: skip to phase 3.

Otherwise read the cited `file:line` for every finding before acting — a
reviewer can be wrong. Handle confirmed findings most severe first:

- **Executable logic** — follow the `test-driven-development` skill (red test
  from an independent expected value, then the fix).
- **Non-logic** (copy, comments, formatting, wiring with no control-flow
  change, declarative desired-state such as dashboards, alerts, charts, and
  manifests) — smallest edit; no test.
- **Disagree / false positive** — skip it and record a concrete technical
  reason for the recap. Do not implement a change that makes the code worse.
- **Already true in the tree** — note it; do not churn.

Smallest change that addresses each confirmed finding. Match existing patterns.
No extra features. No comment slop.

Do **not** start a second review round. One review, then patch, then commit.

If a patch fails (cannot make the change, tests will not go green): **stop**.
Do not commit. Report what landed and what did not.

### 3. Commit

Read and follow the `commit` skill on the resulting tree (original work plus
patches).

Pass `--no-verify` into that skill only when the user opted out. Otherwise the
commit skill's verify-before-commit rule stands — reuse a passing run from this
conversation only when no files changed after it.

Do not push.

## Report

After commit, one short recap:

- Review: N findings from `reviewer`
- Patched: what was fixed vs skipped (one line each)
- Commits: SHAs and subjects the `commit` skill created

## Do not

- Review the diff yourself instead of spawning the `reviewer` subagent
- Stop after printing the review or ask whether to implement or commit
- Copy the `commit` workflow into this file
- Run a second review round
- Push
