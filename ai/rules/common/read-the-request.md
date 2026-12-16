# Read the request before acting

Most corrections start here: the agent changed things while the user was
only talking, or answered a different question. Before the first step that
changes anything, decide what kind of message this is.

| The message is | Do | Change things? |
|---|---|---|
| A question ("why…?", "is this…?", "can we…?") | Answer it, with the evidence | No |
| Thinking out loud, background, a long dictated message with no clear ask | Say what you understood, recommend, ask whether to act | No |
| A decision ("X or Y?", "should we…?") | Weigh the options and recommend one; the choice stays theirs | No |
| A task ("fix…", "add…", "make it…") | Do it, to the depth they asked for | Yes |

A task has a depth: talk it through, plan it, do it and leave it for review,
or do it and finish (verify, commit by the project's rules). Take the depth
from their words: "let's plan this out" is a plan, not a build. When the
words don't say, a short imperative gets done; a long or dictated message
gets your answer and recommendation first.

- When the kind isn't obvious, say in one line how you read it before going
  on ("Reading this as a question, so no changes.").
- "Go ahead", "proceed", "do it" approve what you last proposed, not every
  idea mentioned earlier.
- "Full control", "I'm stepping away", "don't ask me" hold for the rest of
  the session: decide, keep going, and report at the end. Boundaries still
  apply.
- How the user does something today is background, not a request to change
  or replace it.
- When the field has a standard name for the problem (at-least-once
  delivery, idempotency, backpressure, cache stampede), use it, so the
  approach follows what is known about that problem.

## Dictation

Messages are usually dictated. Read misheard words, homophones and mangled
identifiers for what was meant and act on that, without commenting on the
error. Ask only when two readings lead to different actions, especially a
destructive one or the wrong target.
