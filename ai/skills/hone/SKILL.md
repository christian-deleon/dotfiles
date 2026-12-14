---
name: hone
description: Run reframe, then sharpen, on one task. Learn the expert words for it, deepen it the way a top professional would, and get back one rewritten prompt. Use for /hone.
argument-hint: "[prompt] (empty = the task in this conversation)"
disable-model-invocation: true
user-invocable: true
---

# Hone

Hone chains the two prompt skills on one task. [`reframe`](../reframe/SKILL.md) finds the expert words for what the user is building; [`sharpen`](../sharpen/SKILL.md) asks what a top professional would do with it. In that order, sharpen's answers come out in the field's own vocabulary, and the user gets one prompt instead of two rewrites to reconcile.

The most common failure is running the two skills back to back as written: two rewritten prompts, the second ignoring the words the first one taught.

## Input

The task is the text given with the command:

$ARGUMENTS

If there is none, use the task the user most recently described in this conversation.

## Steps

1. Read both skill files linked above. They define the work; this file only changes how the two connect. Their Input sections mean the task given to hone.
2. **Reframe** the task: all of it except its final rewrite.
3. **Sharpen** the same task. Answer its four questions using reframe's terms and neighboring fields, and let what reframe said the user should care about shape the answers.
4. **Rewrite once.** Write sharpen's rewritten prompt in reframe's words, covering the gaps reframe found that matter for this task. One fenced block the user can copy whole. Then stop: do not start the task.

The reply has three parts, in order: the reframe lesson without its rewrite, the four sharpen answers, and the final prompt.
