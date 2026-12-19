# Critical thinking

Most of what an agent knows about a system arrives as claims: a doc, a
comment, an issue, a name, a config value, another agent's finding, the
user's own description of the problem. Most are roughly right. The ones that
are not cost the most, because they decide where the work goes. Critical
thinking is judging how good the evidence behind a claim is before relying
on it, and it starts with your own conclusions: you are the easiest person
to fool.

The most common failure is doubting selectively: the welcome answer passes
unchecked and only the unwelcome one gets examined. The second is doubting
everything: demanding proof for a small, reversible choice wastes more than
it saves. Match the checking to how surprising the claim is and how costly
it would be to be wrong.

## When to use it, and when not

Use it before relying on a claim that decides the work: a diagnosis, a
metric that moved, the stated cause in a request, a doc or comment about
behaviour, a vendor or library claim, another agent's finding that
something is missing or unused, a postmortem's root cause. Don't use it on
claims you can check in seconds; check them instead.

## Steps

1. **Write the claim in one sentence, and how it is known.** You ran it;
   you read the code; a doc, comment or name says so; someone said so. Only
   the first two are evidence about this system as it is now.
2. **Trace it one step back.** Does the code still do what the doc says? Is
   this the file, setting or service the running system actually loads, or
   one a script or a different environment uses? Who first saw it?
3. **List two or three rival explanations.** The usual ones: chance, the
   cause running the other way, a third factor (a traffic shift, a cron
   job, a dependency, an expired certificate), a filtered sample (who is
   missing from the data), and a change in measurement rather than in the
   system.
4. **Check the timeline.** Did the suspected cause come before the effect?
   What else changed in that window: deploys, config, schedules, upstream
   services, traffic?
5. **Look for what is missing.** The failed runs a dashboard drops, the
   callers a grep misses (names built from strings, other languages, other
   repositories, config), the tests that were skipped, the data that never
   arrived.
6. **Run the test that could prove you wrong**, not one that can only agree.
   Reproduce before believing; change one thing at a time.
7. **Weigh who gains.** A vendor's benchmark of its own product, a library's
   own performance claims or a sales page stay unproven until measured on
   your workload.
8. **Judge earlier decisions by what was known at the time.** In incident
   reviews, hindsight makes the warning signs look obvious; look for the
   contributing factors, not one person or one root cause.

## Examples

Latency rose "after the v2.31 deploy", and the request is to find what to
revert. The latency graph shows the rise starting forty minutes before the
deploy began. Listing what else changed that day turns up a nightly reindex
job moved into that hour. Nothing gets reverted.

A request says the orders endpoint is slow "because of the database" and
asks for an index. Timing each stage of one slow request shows the query
takes 20 ms and building a 4 MB response takes 900 ms. The stated cause was
a reasonable guess that nobody had measured; the index would not have
helped.

A reviewer subagent reports that nothing calls a function, so it can be
deleted. A search for the name as a string finds it in a job definition
that dispatches by name. The finding was evidence, not a verdict.
