---
name: how
description: Explain how a part of the codebase works, from the code itself, as a walkthrough a senior engineer new to the area could start working from. Also answers where something should live and which layer owns it. Use for /how.
argument-hint: "[what to explain] (empty = what the conversation is about)"
disable-model-invocation: true
user-invocable: true
---

# How

How explains the code as it runs today: the pieces, how control and data move between them, where the entry points are, and which part owns what. The reader is a senior engineer who has never worked in this area and wants a mental model good enough to start changing it. Why the code is shaped this way is the [`why`](../why/SKILL.md) skill's job.

The most common failure is a tour of files: every module with a sentence each. That is an index, not an explanation. Follow one real path through the code and hang the pieces on it.

## Input

The question is the text given with the command:

$ARGUMENTS

If there is none, explain the part of the code the conversation is about. If the question could mean more than one thing, say which reading you took and go; the user can redirect.

## Explore

Read the code yourself when the area is small or you already know where it lives. When answering needs a wide hunt across several directories or an unfamiliar codebase, send the search to the scout subagent and keep only its `file:line` findings. Open the spots the explanation leans on before you write about them: the scout finds, it does not explain.

## Explain

- **Start with what it is**, in one or two sentences, with its common name if it has one.
- **Walk one real path** through it: a request, a command, an event. Name each piece as the path reaches it, with a `file:line` anchor.
- **Show the boundaries**: what each piece owns, what it calls, and where state lives.
- **For placement questions** ("where should this live", "which layer owns this"), answer with the rule the codebase already follows and two or three existing examples of it. If the code follows no single rule, say so.
- **Draw a small text diagram** when three or more pieces talk to each other.

Stop at a model the reader can work from, and offer to go deeper on any piece.
