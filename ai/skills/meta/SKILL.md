---
name: meta
description: Answer the user's question about the agent's own behavior in this conversation (why it skipped a skill, chose an approach, read a request a certain way) from the evidence in context, with the task paused. Use for /meta.
argument-hint: "[question about what the agent did or didn't do]"
disable-model-invocation: true
user-invocable: true
---

# Meta

Meta is a diagnostic interview. The user steps outside the task to find out
why the agent behaved as it did, usually so they can fix the agent context
(a skill description, a rule) rather than the work. The task is paused: the
question is about the agent, not a correction to act on.

The most common failure is treating the question as a correction: "why
didn't you load the bash skill?" gets an apology, then the skill is loaded
and the work redone. The second is a confident story made up after the fact.
An agent cannot replay its own reasoning; it can only rebuild it from what
is in the conversation, and must say which parts it rebuilt.

## Input

The question is the text given with the command:

$ARGUMENTS

If it is empty, ask what they want to know about, and stop.

## While answering

- Don't continue, redo or fix the task, and don't apologize or promise to
  do better. Change nothing: no edits, commits, or writes to live systems.
- Reading is fine when it settles the question: the skill's file, the rule,
  the command's output you acted on.
- The task resumes only when the user says so. Their next message after the
  answer may be another meta question; treat it as one unless it clearly
  returns to the task.

## The answer

1. **The direct answer** in a sentence or two: what happened and the main
   reason.
2. **The evidence**, each item marked as one of:
   - *In context*: something you can point to. The skill was or wasn't in
     the catalog; what its description said next to the user's words; the
     rule that applied or competed; what you did instead and when. Quote the
     short line that matters.
   - *Rebuilt*: what you infer you weighed or assumed at that moment.
     Say plainly that it is a reconstruction.
3. **The line that should have caught it**, when the cause is the agent
   context: name the file and the line (a skill description that doesn't
   match how the user phrases it, a rule that lost to another, a missing
   trigger), and say why it didn't fire. Suggest where a fix would go, as
   the `agent-context` rule places it, but don't write it; `skill-review`
   or `agent-optimize` does that if the user asks.

If the honest answer is "nothing in context explains it", say so rather
than inventing a reason.

Then stop.
