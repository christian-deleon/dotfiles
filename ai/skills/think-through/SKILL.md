---
name: think-through
description: Pick and apply the kind of thinking a hard engineering problem needs — second-order, inversion, systems, critical, probabilistic or first principles. Use when a choice is hard to undo, a problem spans several parts or keeps coming back, the cause is uncertain, a fix has failed twice, or the user asks to think it through. Also /think-through.
argument-hint: "[the choice, change or problem] (empty = the one under discussion)"
user-invocable: true
---

# Think it through

Most engineering work needs no special thinking: read it, change it, check
it. That is first-order thinking, and it is the right default. A few problems
punish it: a choice that cannot be taken back, a fault that belongs to the
whole system and not to the part in front of you, a cause that is only a
guess. Each calls for a different kind of thinking. This skill sizes the
problem, picks the kind that fits, and points to its method in this folder.
Read only the files the problem needs.

The most common failure is ceremony: running every method on a small task,
or answering a hard one with an essay. Thinking harder should change what
you check and what you choose, not how much you write. The second is filler:
"may add maintenance burden" fits any decision, so every line names the
actor, the number or the thing forced. The third is building for what you
found: a later effect or a failure path is something to tell the user and,
at most, a reason to pick between options of similar size.

## Input

The problem is the text given with the command:

$ARGUMENTS

If there is none, use the choice or problem under discussion.

## Size it

Routine means easy to undo, local, and the cause is known. If it is, say so
in a line and do the work; nothing below applies.

Otherwise, say in one line what makes it hard, and read the file that fits:

| What makes it hard | Read | It gives you |
|---|---|---|
| A choice that is hard to undo, or that other code, people or automation will depend on | [second-order.md](second-order.md) | What it sets off later, and what will react to it |
| A change about to ship that could go badly: a migration, a delete, a launch | [inversion.md](inversion.md) | The likely ways it fails, and the guard for each |
| A problem that spans several parts or keeps coming back, or a slow flow | [systems.md](systems.md) | The constraint, the loop, the fix that feeds the problem |
| A claim you are about to rely on: a diagnosis, a metric that moved, a doc, a vendor, another agent | [critical.md](critical.md) | What the evidence supports, and the rival explanations |
| Odds that matter: a risk, an estimate, an intermittent failure | [probabilistic.md](probabilistic.md) | Base rates, ranges, and how sure to be |
| Stuck after two fixes, or nobody can say why it is done this way | [first-principles.md](first-principles.md) | What is true underneath, rebuilt from there |

Most hard problems need one or two. The common pairs:

- **Something others will depend on** (a data shape, an interface, a name in
  config, a default): second-order, then inversion.
- **Platform, reliability or performance work:** systems, then inversion.
  Add first principles when the current design is only habit.
- **An incident or a regression:** critical to settle the cause, systems for
  what let it happen, probabilistic for how likely it is to come back.
- **A review or a recommendation:** critical throughout, probabilistic for
  any claim of risk.

## Report

Five lines at most, ahead of the work: what makes it hard; what you checked
and found, each line specific and marked checked or assumed; what you chose
and what you are trading; what you are not building. First principles has
its own longer report, for problems that earned it.

Mid-task, carry on and put this at the top of your report. Stop only when
the finding means the work will not do what was asked, or the next step is
itself hard to undo.
