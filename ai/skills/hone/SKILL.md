---
name: hone
description: Make a prompt deeper, not bigger, in one pass. Learn the expert words for it, ask what a top professional would check and from what evidence, surface what it takes for granted, then rewrite it with the user's structure kept and offer to carry on with it. Use for /hone.
argument-hint: "[prompt] (empty = the task in this conversation)"
disable-model-invocation: true
user-invocable: true
---

# Hone

Hone takes the user's prompt and returns the version a top professional in
that field would work from: the same goal and scope, in the field's own
words, worked from better evidence, checked by something outside the agent.
Then it offers to carry on with that version in this session.

The most common failure is making the prompt bigger instead of deeper: more
deliverables, a wider scope, a different direction. A deeper prompt asks for
the same outcome from rawer material, with sharper methods, proved by
something that can fail. The second failure is changing what was asked: a
question comes back as a work plan.

## Input

The prompt is the text given with the command:

$ARGUMENTS

If there is none, use the task the user most recently described in this
conversation. Read the files and code it touches first, so the answers fit
this prompt and not the whole genre.

## Steps

1. **Reframe it.** Read [`reframe`](../reframe/SKILL.md) and do its short
   lesson: the kind of request, then 3 to 5 terms. Skip its rewrite.
2. **Answer five questions**, a few sentences each, in those terms. An answer
   that would fit any prompt is the failure this step exists to catch.
   1. What would a top professional do or check here? Name the field and the
      practice, not "be thorough".
   2. What raw material would they start from: the source itself (logs, the
      spec, the data, the upstream code) rather than a summary of it?
   3. Which methods and tools would they use, and what for?
   4. What, other than the agent or the user, would show the result is
      right: a test, benchmark, measurement or real run that can fail, or for
      a question, the line of code or number the answer must rest on?
   5. What does the prompt take for granted? List the beliefs it rests on,
      mark each as checked or assumed, and name the assumed one that the
      most depends on and the cheapest way to check it.
3. **Rewrite once**, in one fenced block. Keep the user's structure, order
   and emphasis, in reframe's words. Add only what the five answers say
   about how to do and prove the same thing; the cheapest check from
   question 5 comes first. A task tells the agent to prototype any choice an
   experiment can settle and names the outside check as the bar for done. A
   question, decision or thinking out loud asks for the answer backed by
   that evidence, with read-only checks only. Leave choices no check can
   settle (direction, taste, priority) to the user, as questions.
4. **What changed**: a short list of what the rewrite added or reworded, and
   anything you'd suggest that is not in the prompt, kept outside it.

The reply has four parts, in order: the terms, the five answers, the
rewritten prompt, what changed. Then ask: "Go with this?" If the user says
yes, carry on in this session with the rewritten prompt as their request,
read by the `read-the-request` rule like any other message.
