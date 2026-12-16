---
name: bro
description: "Restate your last reply in plain everyday words, shorter, same facts, no jargon. Use when the user says it was confusing or too dense ('you're confusing me', 'say that like a human'), or /bro."
user-invocable: true
---

# Bro

Bro rewrites your previous reply so a person can follow it on one read: the same facts in everyday words and short sentences, like one person telling another. Replies are already supposed to sound like this; bro is the fix for one that didn't.

The most common failure is answering again instead of restating: new advice, new caveats, a fresh plan. Bro changes how the last message said it, not what it said.

## Rules

- **Rewrite only your last reply**, not the whole conversation and not a new answer.
- **Same facts.** Add no advice, caveats or next steps that weren't there, and drop none that mattered.
- **Plain words.** Say what the jargon means, spell out acronyms or drop them, and cut the hedging.
- **Shorter where possible.** Cut the filler.
- **Just say it.** No "put simply" or "in plain English" lead-in.
- **If the last reply was already plain**, say so in one line and give a slightly tighter version.

## Example

Last message:

> The reconciliation loop failed because the HelmRelease drifted — the controller couldn't apply the desired state due to a Conflict on the Deployment's generation field.

Bro version:

> Flux tried to update the app, but Kubernetes rejected it because something else had already changed the Deployment. The install is stuck until that conflict is cleared.
