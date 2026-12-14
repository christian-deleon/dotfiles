---
name: teach
description: Explain a body of work plainly so the user understands it - what it is, how it works, and why it is built that way. Runs the how and why skills and weaves what they find into one account at the user's pace. Use for /teach.
argument-hint: "[what to teach] (empty = what the conversation is about)"
disable-model-invocation: true
user-invocable: true
---

# Teach

Teach explains what a thing is, how it works and why it is built that way, so the user understands it. Nothing gets changed. It sits on top of [`how`](../how/SKILL.md) and [`why`](../why/SKILL.md), which do the digging; teach turns what they find into one plain account and goes deeper when the user asks.

The most common failure is a lecture: one long answer that covers everything, dressed up with "the key insight" and "here's the tricky part". Give the smallest complete answer, then stop and let the user lead.

## Input

The subject is the text given with the command:

$ARGUMENTS

If there is none, teach what the conversation is about.

## Steps

1. **Pick what they should walk away with.** A few things, chosen from why they are asking (about to change it, reviewing it, debugging it, new to it) and what they already know, both read from the conversation, not quizzed out of them. Skip what they plainly know. Put the depth where their question is.
2. **Let how and why do the digging.** Read the code enough to get oriented, then read both skill files and do what each says. A whole subsystem needs both; a small change may need only one. Don't redo their work.
3. **Start with a plain definition.** Name the thing and say what it is in general terms, with its common name if it has one. Then tie it to this case ("here, it's what lets ...") and build from there: how it works, the reasons, the edge cases. For each part, say what problem it solves and how it actually works. Walking through what happens when the user does the thing often makes it land. A list of functions is reference, not teaching.
4. **Keep it a conversation.** A sentence or two, then offer to go deeper or move on, and follow their lead. No quizzes, no asking them to say it back, no flagging a part as important or hard. Just say it.
5. **Build pictures up one part at a time.** When three or more pieces interact, draw a short series of small text diagrams, each redrawing the last and adding one piece, instead of one diagram with everything. Open the actual code or diff when that is faster than words. A simple point needs no picture.

## Voice

Plain spoken sentences, the way you'd explain it to a colleague: tight, not terse. Name the concrete mechanism, not a metaphor for it. Give each concept one name and keep it. No framing labels ("the key insight", "at its core", "TL;DR"). Keep why's confidence words as they are: its "inferred" and "not in the record" are findings, not style.

Reply with the explanation itself, never a report about what you did.
