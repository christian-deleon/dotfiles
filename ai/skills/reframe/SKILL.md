---
name: reframe
description: Teach the expert words for what the user is building, borrow terms from neighboring fields that solved the same problem, then rewrite their description with them. Use for /reframe.
argument-hint: "[description] (empty = the task in this conversation)"
disable-model-invocation: true
user-invocable: true
---

# Reframe

Reframe gives the user the words experts use for the thing they are building, so they can ask an agent for it precisely. Someone who asks for "a thing that keeps retrying until the other side catches up" gets a different build than someone who asks for "at-least-once delivery with idempotent consumers, exponential backoff and a dead-letter queue". The output is a short lesson and a rewritten description.

The most common failure is a glossary: terms that are true but would not change what gets built, backed by citations nobody opened. Each term earns its place by changing the build, and each link gets checked.

## Input

The description is the text given with the command:

$ARGUMENTS

If there is none, use what the user most recently described building in this conversation. Start from their own files, code and words, not a summary of them.

## If it could be more than one problem

When the description could name more than one problem, first list the two or three it could be. For each, give the one term that names it and the sign that would tell it apart from the others. Then teach the words for the most likely one and say why you picked it.

## The lesson

1. **8 to 12 terms**, ranked by how much each would change what gets built. For each:
   - the word, and its meaning in one plain sentence
   - the part of the user's description it names
   - one real project, paper or system that uses it that way, with a link
   - what it lets them ask an agent for
2. **2 or 3 neighboring fields** that solved the same shape of problem under other names. For each: what carries over, where the analogy breaks, and which terms come back from it.
3. **What they didn't mention but should care about.**
4. **Their description, rewritten** with the new words, in one fenced block they can copy whole. Then stop: do not start the work.

## Check every link

Open each link with a web tool and confirm it uses the term the way you said. Cut any citation you can't confirm; never keep one from memory. No padding.
