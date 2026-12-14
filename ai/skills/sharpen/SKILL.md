---
name: sharpen
description: Make a prompt deeper, not bigger, then rewrite it as the same kind of request. Asks what a top professional would do or check, from what raw material, with which methods, and what outside evidence would prove the result or the answer right. Use for /sharpen.
argument-hint: "[prompt] (empty = the user's last prompt in this conversation)"
disable-model-invocation: true
user-invocable: true
---

# Sharpen

Sharpen rewrites the user's prompt the way a top professional in that field would take it on: the same goal, worked from better inputs with real methods, and proved by something outside the agent. A task becomes the version they would do; a question becomes the version they would investigate before answering. The output is a rewritten prompt the user can hand to an agent.

The most common failure is making the prompt bigger instead of deeper: more deliverables, more screens, a wider scope. A deeper prompt asks for the same outcome from rawer material, with sharper methods, judged by something other than the agent's own say-so. The second is changing what was asked: a question comes back as a work plan.

## Input

The prompt is the text given with the command:

$ARGUMENTS

If there is none, use the user's last prompt before the command. Read the files and code it touches before answering, so the answers fit this prompt and not the whole genre.

First decide what kind of request it is, as [`reframe`](../reframe/SKILL.md) defines it: a question, a task, a decision or thinking out loud. Background the user gives along the way is context, not a spec. Say in one line which kind you read it as.

## Answer four questions first

1. **What would a top professional do or check here that the prompt doesn't ask for?** Name the field and the specific practice, not "be thorough" or "add tests". For a question, that is what they would look at before answering.
2. **What raw material would they start from?** The source itself (logs, traces, the spec, the data, the upstream code) instead of a summary, a dashboard, or someone's account of it.
3. **Which methods and tools would they use?** Name each one and what it is for here.
4. **What, other than the agent or the user, would show the result is right?** For a task: a test, benchmark, reference implementation, measurement, or real run, something that can fail. For a question: the evidence the answer must rest on, such as the line of code, the log entry, or a number recomputed from the source.

A few sentences each. An answer that would fit any prompt is the failure this step exists to catch.

## Rewrite the prompt

Rewrite the user's prompt to ask for exactly what the four answers describe, as the same kind of request with the same goal and scope. It adds depth, not deliverables. Leave choices no experiment or check can settle (product direction, taste, priorities) to the user, phrased as questions; list only choices that are really theirs.

- **A task:** tell the agent to prototype any choice an experiment can settle and recommend an option based on what it observed. Name the outside check from question 4 as the bar for done.
- **A question, a decision or thinking out loud:** ask for the answer backed by the evidence from question 4. The agent may run read-only checks to get it (read code and logs, recompute a number, run a query, inspect a config), never experiments or changes. Where only an experiment would settle it, the answer says so and names the experiment instead of running it. A decision gets its options weighed against that evidence, and the choice stays the user's.

Put the rewritten prompt in one fenced block the user can copy whole. Then stop: do not answer it or act on it.
