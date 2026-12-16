---
name: reframe
description: Teach the expert terms for what the user is asking or describing, then rewrite their prompt in those terms as the same kind of request, keeping their structure. Short by default; "full" gives the whole lesson. Use for /reframe.
argument-hint: "[full] [prompt] (empty = the user's last prompt in this conversation)"
disable-model-invocation: true
user-invocable: true
---

# Reframe

Reframe puts the user's prompt the way an expert in the field would, so the
agent that reads it works on the actual problem. Someone who asks "why does
it keep sending the same message twice?" gets a vaguer answer than someone
who asks "is this at-least-once delivery without an idempotent consumer, and
where should deduplication happen?". The output is a short lesson and the
rewritten prompt.

The most common failure is redirecting the prompt: a question comes back as a
work order, an open "should we?" comes back decided, a side remark becomes
scope, or the rewrite reorders and reweights what the user said until it is
a different request. The second is a glossary: terms that are true but would
not change what an agent does with the prompt.

## Input

The prompt is the text given with the command:

$ARGUMENTS

If it starts with `full`, give the full lesson (below). If there is no
prompt, use the user's last prompt before the command. Start from their own
files, code and words, not a summary of them.

## What kind of request it is

Decide from the user's own words, as the `read-the-request` rule defines it:
a question, thinking out loud, a decision, or a task. Background they give is
context, not a spec. If the prompt mixes kinds, keep the mix and the order.
Say in one line which kind you read it as.

When the prompt could name more than one problem, list the two or three it
could be, with the one term that names each and the sign that tells them
apart. Then teach the most likely one and say why you picked it.

## The lesson

Short (the default):

1. **3 to 5 terms**, ranked by how much each changes what an agent does with
   the prompt. For each: the word and its meaning in one plain sentence, the
   part of the user's prompt it names, and what it lets them say or ask more
   precisely.
2. **One neighboring field** that faced the same shape of problem, in two
   sentences, only when it brings back a term worth having.

Full (`full`, or when the user asks for more): 8 to 12 terms, each with one
real project, paper or system that uses it that way, with a link; and 2 or 3
neighboring fields, each with what carries over, where the analogy breaks,
and which terms come back from it. Open every link with a web tool and
confirm it uses the term the way you said; cut any citation you can't
confirm.

## The rewrite

1. **Their prompt, rewritten** in one fenced block they can copy whole. Keep
   their structure, order and emphasis: replace their words with the
   precise ones and drop filler, but add no new asks. It is the same kind of
   request with the same scope: a question stays a question, a decision
   stays open.
2. **What changed**: a short list mapping their words to the new ones, so
   they can see the prompt was sharpened, not redirected.
3. **Worth considering, not added**: anything they didn't mention but should
   care about, as a separate list outside the prompt. It goes in only if
   they say so.

Then stop: do not answer the prompt or act on it.
