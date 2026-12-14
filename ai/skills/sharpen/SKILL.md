---
name: sharpen
description: Make a task deeper, not bigger, then rewrite the prompt for it. Asks what a top professional would do, from what raw material, with which methods, and what outside check would prove the result right. Use for /sharpen.
argument-hint: "[prompt] (empty = the task in this conversation)"
disable-model-invocation: true
user-invocable: true
---

# Sharpen

Sharpen turns a task into the version a top professional in that field would do: the same goal, built from better inputs with real methods, and proved by an outside check. The output is a rewritten prompt the user can hand to an agent.

The most common failure is making the task bigger instead of deeper: more deliverables, more screens, a wider scope. A deeper task asks for the same outcome from rawer material, with sharper methods, judged by something other than the agent's own say-so.

## Input

The task is the text given with the command:

$ARGUMENTS

If there is none, use the task the user most recently described in this conversation. Read the files and code it touches before answering, so the answers fit this task and not the whole genre.

## Answer four questions first

1. **What would a top professional do here that the prompt doesn't ask for?** Name the field and the specific practice, not "be thorough" or "add tests".
2. **What raw material would they start from?** The source itself (logs, traces, the spec, the data, the upstream code) instead of a summary, a dashboard, or someone's account of it.
3. **Which methods and tools would they use?** Name each one and what it is for in this task.
4. **What, other than the agent or the user, would show the result is right?** A test, benchmark, reference implementation, measurement, or real run: something that can fail.

A few sentences each. An answer that would fit any task is the failure this step exists to catch.

## Rewrite the prompt

Rewrite the user's prompt to ask for exactly what the four answers describe. The rewrite:

- Keeps the user's goal and scope. It adds depth, not deliverables.
- Tells the agent to prototype any choice an experiment can settle, and to recommend an option based on what it observed.
- Leaves choices no experiment can settle (product direction, taste, priorities) to the user, phrased as questions. Only list choices that are really the user's.
- Names the outside check from question 4 as the bar for done.

Put the rewritten prompt in one fenced block the user can copy whole. Then stop: do not start the task.
