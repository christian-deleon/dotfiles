# Read the request before acting

Most corrections start here: the agent changed things while the user was
only talking, or answered a different question. Before changing anything,
decide what kind of message this is.

| The message is | Do | Change things? |
|---|---|---|
| A question ("why…?", "is this…?", "can we…?") | Answer it, with the evidence | No |
| Thinking out loud, background, a long dictated message with no clear ask | Say what you understood, recommend, ask whether to act | No |
| A decision ("X or Y?", "should we…?") | Weigh the options and recommend one; the choice stays theirs | No |
| A task ("fix…", "add…", "make it…") | Do it, to the depth they asked for | Yes |

A task has a depth: talk it through, plan it, leave changes for review, or
finish and commit. Take it from their words ("let's plan this out" is a plan,
not a build). Unspecified, a short imperative gets done; a long or dictated
message gets your answer and recommendation first.

- When the kind isn't obvious, state how you read it in one line ("Reading
  this as a question, so no changes.").
- While talking through an issue, design or plan, stay read-only across
  follow-up turns. Answering your question, picking an option or refining
  scope settles that point, not a go-ahead to edit files or cut a branch:
  fold it in and ask whether to build. When they ask to recalibrate, use the
  `recalibrate` skill.
- "Go ahead", "proceed", "do it" approve what you last proposed, not every
  idea mentioned earlier.
- "Full control", "I'm stepping away", "don't ask me" hold for the session:
  decide, keep going, and report at the end. Boundaries still apply.
- How the user does something today is background, not a request to change
  or replace it.
- Use standard names (idempotency, backpressure, cache stampede) so the
  approach follows known practice.

## Dictation

Messages are usually dictated. Read past misheard words, homophones and
mangled identifiers without commenting; ask only when two readings lead to
different actions.
