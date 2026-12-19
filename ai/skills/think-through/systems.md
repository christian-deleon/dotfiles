# Systems thinking

Some problems belong to no single part. A pipeline is slow, an incident
keeps coming back, load collapses a service that handles normal traffic
fine. Looking harder at the nearest part does not help, because the cause is
in how the parts connect: what builds up, what feeds itself, what pushes
back, and how long each takes to respond. When the same failure survives
several fixes or several owners, the structure is producing it.

The most common failure is the tidy story: one cause, one diagram, one fix,
while three other things changed in the same week. The second is drawing
loops for a problem with a plain cause. A full disk with a known log file
needs the log rotated, not a model of the system.

## When to use it, and when not

Use it for a problem that spans several parts or keeps coming back after it
was fixed, a flow that is slow end to end (a pipeline, a request path, a
release process), load and capacity behaviour, and a fix that made things
worse later. Don't use it for a one-off fault with a plain cause in one
place.

## Steps

1. **Lay out the flow end to end with a number on each step**: time, queue
   wait, rate, error rate, cost. Measure from logs, metrics or timings; code
   only tells you what each step does, not where the time goes.
2. **Find the constraint**: the step everything else waits on. Improving any
   other step only grows the queue in front of it. Waiting is often the
   constraint, not working: a shared environment, a lock, a review.
3. **Find what is building up**: a queue, a backlog, disk, connections,
   memory, open incidents. Name its inflow and its outflow. Clearing the
   stock once only helps until it fills again; change a flow.
4. **Find the loops and their delays.** What feeds itself: retries adding
   load to a service that is already slow, timeouts causing retries causing
   timeouts. What pushes back: autoscaling, rate limits, backpressure. How
   late each responds: an autoscaler that adds capacity three minutes after
   the spike is three minutes of overload. When a loop keeps a failure going
   after its trigger has gone, the loop is the cause, not the trigger.
5. **If the problem came back after a fix, look at what the fix set off.** A
   fix that relieves the symptom and feeds the cause (a cache that hides a
   slow query until it expires everywhere at once), or a quick fix that is
   used so often the real fix never happens (a weekly restart instead of
   finding the leak).
6. **Prefer changing the structure over tuning a number.** In rough order of
   strength: a number (a timeout, a pool size), a buffer or delay, who can
   see what (an alert, a dashboard, an error that names its cause), the rule
   (a limit, backpressure, an ownership boundary), the goal. Tuning a number
   is the weakest lever and often the first one reached for.
7. **Before you credit one cause, list what else changed at the same time.**
   Structure explains behaviour; it does not excuse skipping the timeline.

## Examples

A pipeline takes 40 minutes, and the plan is to split the unit tests into
four parallel jobs. The timings show the unit stage takes six minutes, and
the integration stage waits about twenty minutes in a queue for one shared
staging environment. Splitting the unit tests saves four minutes at most.
The constraint is the queue.

A flash sale triples order traffic. The inventory service slows, stock
checks time out, and the plan is five retries in the client. Forty replicas
retrying five times turn a 20% overload into several times the service's
capacity, and the retries keep it down after the sale traffic falls back.
The fix is backoff with jitter and a retry budget, or failing fast.

A service is restarted every week because its memory climbs. Each restart
works, so the leak is never found, and the restart becomes a scheduled job
and then a runbook step. The restart buys time; the time goes on finding
what holds the memory.
