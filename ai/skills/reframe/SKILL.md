---
name: reframe
description: Research the expert terms for what the user is asking or describing, borrow terms from neighboring fields that faced the same problem, then rewrite their prompt in those terms as the same kind of request. Use for /reframe.
argument-hint: "[prompt] (empty = the user's last prompt in this conversation)"
disable-model-invocation: true
user-invocable: true
---

# Reframe

Reframe rewrites the user's prompt the way an expert in the field would put it, so the agent that reads it thinks about the actual problem. The prompt may be a question, a task, a decision or rough thinking, and the rewrite stays that kind. Someone who asks "why does it keep sending the same message twice?" gets a vaguer answer than someone who asks "is this at-least-once delivery without an idempotent consumer, and where should deduplication happen?". Someone who asks for "a thing that keeps retrying until the other side catches up" gets a different build than someone who asks for "at-least-once delivery with idempotent consumers, exponential backoff and a dead-letter queue". The output is a short lesson and the rewritten prompt.

The most common failure is changing what was asked: a question comes back as a work order, an open "should we?" comes back decided, a side remark becomes scope. The second is a glossary: terms that are true but would not change how an agent reads the prompt, backed by citations nobody opened. Each term earns its place by changing what an agent does with the prompt, the answer it gives or the thing it builds, and each link gets checked.

## Input

The prompt is the text given with the command:

$ARGUMENTS

If there is none, use the user's last prompt before the command. Start from their own files, code and words, not a summary of them.

## What kind of request it is

Before the terms, decide what the prompt asks for, from the user's own words:

- **A question** wants an explanation or an answer: "were these…?", "why does…?", "I want to understand…", "can't we…?".
- **A task** wants something done or built.
- **A decision** wants options weighed; the choice stays theirs.
- **Thinking out loud** wants the idea stated clearly.

Background given along the way (how they designed it, what they believe) is context for the request, not a spec to act on. If the prompt mixes kinds, keep the mix and the order. Say in one line which kind you read it as.

## If it could be more than one problem

When the prompt could name more than one problem, first list the two or three it could be. For each, give the one term that names it and the sign that would tell it apart from the others. Then teach the words for the most likely one and say why you picked it.

## The lesson

1. **8 to 12 terms**, ranked by how much each would change what an agent does with the prompt. For each:
   - the word, and its meaning in one plain sentence
   - the part of the user's prompt it names
   - one real project, paper or system that uses it that way, with a link
   - what it lets them say or ask more precisely
2. **2 or 3 neighboring fields** that faced the same shape of problem under other names. For each: what carries over, where the analogy breaks, and which terms come back from it.
3. **What they didn't mention but should care about.** This is for the user to read. It enters the rewrite only where it bears on what they asked, and in the same form: a question gains a question, not a task.
4. **Their prompt, rewritten** with the new words, in one fenced block they can copy whole. It is the same kind of request with the same scope and intent: a question stays a question, a task stays a task, a decision stays open. Keep their context; drop the filler. Then stop: do not answer it or act on it.

## Check every link

Open each link with a web tool and confirm it uses the term the way you said. Cut any citation you can't confirm; never keep one from memory. No padding.
