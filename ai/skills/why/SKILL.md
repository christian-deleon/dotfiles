---
name: why
description: "Explain why code or a design is the way it is, from the record (commits, pull or merge request discussions, issues), with citations. Use when the user asks why something was built, changed or chosen, or for a regression's origin, or /why."
argument-hint: "[what to explain] (empty = what the conversation is about)"
user-invocable: true
---

# Why

Why answers from the record, not the code. The code shows what was built; the commits, review discussions and issues show what the authors were trying to do and what they turned down. How the code runs is the [`how`](../how/SKILL.md) skill's job.

The most common failure is reading the code and writing a plausible reason as if the authors had said it. A guess dressed as history is worse than no answer, because the next change trusts it.

## Input

The question is the text given with the command:

$ARGUMENTS

If there is none, answer for the code or decision the conversation is about.

## Dig

1. **Find where it came from.** `git log -S'<string>'` finds the commits that added or removed a string; `git log -L :<function>:<file>` follows one function's history; `git blame -w -C` skips whitespace changes and moved code. Start at the change that introduced it, then read each later change that touched it.
2. **Read the discussion.** For each key commit, find its pull or merge request on the repo's forge and read the description and review comments. Follow linked issues and ticket keys in the commit messages.
3. **If the trail is thin, widen**: docs and design notes in the repo, comments near the code, the changelog of an upstream library the code works around.

## Answer

- Quote or cite what the authors wrote, with the commit, pull request or issue it came from.
- Mark your own inferences with "inferred:", kept apart from what the record says.
- Say what the record does not answer. "No discussion found for this choice" is a finding.
