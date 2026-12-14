---
name: blast-radius
description: Find what a change could break outside its diff before it ships, and prove the one fact it is safe because of by running real code. Use for /blast-radius, before merging a change you don't fully trust, or to check what a small diff could break.
argument-hint: "[diff, branch, commit or PR] (empty = the current change)"
disable-model-invocation: true
user-invocable: true
---

# Blast radius

Blast radius finds what a change breaks somewhere else. [`how`](../how/SKILL.md) says what code does and [`why`](../why/SKILL.md) says why it is shaped that way; blast radius says what this change does to everything around it. Listing the callers is not the job, since grep does that in a second. The job is the breakage grep won't show.

The most common failure is a writeup that sounds right. It reads as convincing whether or not it is true. So the deliverable is not the writeup: it is the one or two facts the change's safety rests on, proved by running code.

## How sure are you

Take each fact the change's safety depends on as far down this ladder as is cheap, and say where it stopped.

| Level | Evidence |
|---|---|
| 1 | You said so. Worth nothing on its own. |
| 2 | You pointed at the line: a real `file:line`, or the library's own source. |
| 3 | You walked the failure step by step and showed it can't be reached. |
| 4 | You ran it: a script or test that calls the real code and fails loudly if you're wrong. |
| 5 | You reproduced it in the running app. |

Level 4 is usually one small script that imports the library the app ships and calls the exact function in question.

## Input

The change is the text given with the command:

$ARGUMENTS

If there is none, use the uncommitted diff, or the current branch against its base when the tree is clean.

## Steps

1. **Read the change.** The diff, the symbols it adds, changes and deletes, and what it now does differently, including what the diff doesn't spell out. For a pull or merge request, read its commits and description too.
2. **Find the one fact it is safe because of.** Most changes that look risky are safe because of a single fact, such as "this call only drops cache entries that are already dead". If that fact holds, most risky cases clear at once. Spend your time here, not on a long list of maybes.
3. **Look where grep stops.** Read the source of the library being called, at its pinned version and with any local patch. Work out when things run: startup, teardown, retries, async ordering. Follow what a symbol search misses: an API's JSON, a database column, a wire format, another language reading the same bytes, a config key, a feature flag, code three hops away.
4. **Be honest about each risk.** Give it a real chance and a real cost. Keep the confirmed ones, and list the ones you checked and cleared separately. Cite a real `file:line`; a search that finds nothing is still an answer. Never make up a caller or an API.
5. **Prove the one fact.** Write a script or test that runs the real code, run it, and paste what happened. Keep the script outside the project tree unless the user wants it kept as a test.

## Reply

- **What it does**: what changed, including the part that isn't obvious.
- **The one fact it's safe because of**: the fact, the ladder level it reached, and the proof. If you couldn't prove it, write "unproven".
- **Risks**: each with how it breaks, the `file:line`, how likely and how bad, and how to check. Paste the proof for the ones that matter.
- **Cleared**: what you checked and why it is fine.
- **Before you merge**: the cheapest test or repro that would catch the real bug, including the script you wrote.

Strip anything private before the writeup goes anywhere public.
