# Second-order thinking

Every change has the effect it was made for and effects nobody chose. The
first is easy to see: the check passes, the page loads, the ticket closes.
The others arrive later, somewhere else, or through something that reacts to
the change, and by then nobody connects them to the choice. An agent is more
exposed to this than a person, because its task ends at the first effect and
it is not there for the rest. [`blast-radius`](../blast-radius/SKILL.md)
asks what a finished diff breaks today; this asks what a choice sets off
over time.

The most common failure is the long chain: each added link makes a story
less likely and more convincing. Stop at two or three links, and go wide
before deep: several first effects each followed one step, not one effect
followed five.

## When to use it, and when not

Use it for a choice that is hard to undo, or that other code, people or
automation will come to depend on: a data shape, a public interface, a name
that ships in config, a platform or dependency, a default, a limit, a gate
or metric, a retry, a workaround, anything a pipeline or reconciler also
manages. Don't use it for what one commit reverts and nothing else builds
on. Say "easy to undo, nothing follows" and move on.

## Steps

1. **State the choice and the options**, including leaving things as they
   are. Say what undoing each would cost once it has shipped. If undoing is
   cheap and nothing depends on it, stop here.
2. **Write the first effects of each option**, good and bad, one line each.
3. **Ask "and then what?" of each line**, once or twice. Four questions
   find most of what matters:
   - **Later:** what does this force, or rule out, the next time this code
     or system changes?
   - **Reaction:** what acts on this? Automation that re-applies, reconciles
     or retries; callers that come to depend on whatever they can observe;
     people and agents who copy the pattern, or meet a gate the easiest way.
   - **Repetition:** fine once; what does it become on every deploy, in
     every service, at ten times the load? Does it feed itself, as a retry
     adds load to the thing already failing?
   - **Where the work goes:** what this removes here, where does it
     reappear? A manual step, someone's memory, whoever is on call.
4. **Make every line specific.** Name the actor or the thing forced: "the
   next apply resets the tag", not "may cause drift". Delete any line that
   could sit under a different decision unchanged.
5. **Check the line the choice turns on**: read the pipeline config, search
   for who reads the field, look at how the limit is enforced. A guess stays
   labelled a guess. Stop a branch when it is only guesses.
6. **Sort what is left:** it changes the choice; it costs nothing to avoid
   now (a neutral name, logic kept out of the handler); it is worth a note
   and a signal to watch; or there is nothing to do. "Nothing follows" is a
   valid result.
7. **Choose, and say what you are trading.** A worse first effect for a
   better later one is often right, such as the refactor instead of the
   patch; say the cost plainly. Build nothing for a case that doesn't exist
   yet: the later effect goes in the reply or the plan, not in the code.

## Examples

A support script patches a running deployment's image tag by hand. The
first effect is the one wanted: support ships a tag without an engineer.
Reaction: the same deployment is managed by a GitOps tool that applies git
on every run, so the patch silently reverts the next time it reconciles. The
choice changes: the script edits the tag in git.

A coverage gate is set at 80% to raise test quality. The easiest way to meet
it is tests that run lines and assert nothing, so coverage rises and the
number stops meaning anything. The gate goes on changed lines with a
reviewer reading the assertions, or it does not go in.

A spend limit is named after the one vendor in use today. Nothing breaks
now. Later: the name ships in every deployment's config, so the day a second
vendor arrives it is either wrong or a coordinated rename. A neutral name
costs nothing today. A per-vendor limit system is not built.

A flaky call gets three immediate retries. Once, that is fine. Repetition:
when the service behind it slows down, every caller triples its load and the
retries keep the outage going. The retry gets backoff and a cap, or the call
fails fast.
