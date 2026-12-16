---
name: first-principles
description: Break a stuck, recurring or high-stakes problem down to what is verifiably true, then rebuild the answer from that instead of from habit or analogy. Use when a fix has failed twice, a failure keeps coming back, a decision is hard to undo, or nobody can say why something is done the way it is.
---

# First principles

Most work should copy what works: the project's existing pattern, the
technology's established practice. That is fast and usually right. It fails
when a problem is stuck, new or expensive, because copying an answer also
copies every assumption inside it. This skill is the slow path for those
cases: separate what is true from what is assumed, then rebuild from the
true part.

The most common failure is doing it in name only: a list of "assumptions"
that were never checked, followed by the same answer as before. Every step
below ends in something written down or something run.

## When to use it, and when not

Use it when a fix has failed twice, when the same failure keeps returning,
when a decision is large or hard to undo, or when the answer to "why do we
do it this way?" is "that's how it's done". Don't use it for routine work: a
rename, a config value, a known error with an obvious cause.

## Steps

1. **State the goal without a solution in it.** "Requests stop timing out
   under load", not "add a cache". A goal that names a mechanism hides the
   other ways to reach it.
2. **Break the problem into its parts** and look at each one separately: the
   stages of the request, the steps of the pipeline, the lines of the bill.
   Measure each part where you can. The part that costs the most is often
   not the one you expected.
3. **List what you believe about the problem**, one line each: what causes
   it, what constrains the fix, what the system does today.
4. **Mark each line.** Checked means you saw it yourself in this session: a
   file, a log, a measurement, a run. Everything else is assumed, however
   obvious it feels. Say where each assumed line came from (the docs, an
   earlier session, "everyone does it", one old incident). A source with a
   stake in the answer, such as a vendor's benchmark of its own product,
   stays assumed until you measure it.
5. **Check the assumption that carries the most**, the one the current plan
   would collapse without, with the cheapest test that could prove it wrong.
   Then write what you would do if it were false: that is often the option
   being ignored. Repeat while cheap checks remain.
6. **Ask why until you reach something you can change.** For a recurring
   failure, ask why it happened, then why of that answer, and stop at a
   cause you can change directly, not at a person or "bad luck".
7. **Separate real limits from inherited ones.** For each constraint, find
   who set it and for what reason: the record first (the `why` skill reads
   commits, merge requests and issues), then the user. Ask even when the
   constraint looks too obvious to question. If the reason no longer holds,
   the constraint doesn't either.
8. **Compare with the minimum.** What is the smallest thing that would meet
   the goal if you started from nothing? The gap between that and the
   current design is mostly habit.
9. **Rebuild from the checked lines only.** Write two or three different
   ways to meet the goal from them, and pick one. Compare it with the
   established practice only afterwards, and keep the established practice
   when it survives that comparison; it usually does, and now you know why.
10. **Explain the answer in plain words**, as to someone new to the system.
    A term you can't unpack marks something you don't understand yet: go
    back and check it.
11. **Test before committing to it.** Find the one belief the new plan
    depends on most and test it small and cheap before the full change.

## Examples

A job is "flaky" and the last two fixes raised timeouts. Beliefs: the
network is slow (assumed, from one log line), the job has enough memory
(assumed), the queue drains in order (checked). Checking memory first, since
the retries would hide an out-of-memory kill, shows the container restarting
under load. The fix is the memory limit; the raised timeouts come back out.

A page takes four seconds and the plan is to add a cache for its query.
Timing each stage shows the query takes 0.2 seconds, rendering 0.3, and a
loop that calls another service once per row 3.4. The cache would have
saved 0.2 seconds; the fix is one batched call.

A service keeps a nightly full export "because the reports need it". Asking
who set that up and why shows the reports read three tables, and the export
predates the read replica. The minimum is a query against the replica; the
export, its storage and its failure alerts go away.

## Output

Report in this order: the goal, the parts and what each one costs, the
belief list with checked or assumed on each, what the checks showed, the
ways you considered and the one you picked, in plain words, and the one
cheap test to run before committing to it.
