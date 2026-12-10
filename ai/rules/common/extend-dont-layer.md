# Extend the mechanism; don't build beside it

Agents default to adding: a new helper next to an existing one, a wrapper, a
mode flag, a second config source, a retry or fallback that hides a broken
step. Each one passes its tests and leaves two things doing one job, so every
later fix has to land twice and the copies drift. Tests never catch this,
which is why it accumulates.

## Whose code it is

- **The user's own projects:** you are the owner and long-term maintainer of
  this code, and its design is up to you. Leave the structure better than you
  found it.
- **Code the user does not own** (upstream contributions, shared work
  repositories): still reuse and extend what exists, but propose a wider
  consolidation instead of doing it. Reviewers there pay for every extra line.

## Before adding a mechanism

Before you add a helper, handler, hook, wrapper, config source, state file,
retry, fallback or flag, search for whatever already does that job. Name it in
your plan or report, or say what you searched to rule one out.

## Then

- **Same job:** extend the existing one. No copy, no wrapper, no parallel path.
- **Same job, wrong shape:** reshape it until the change is easy, then make
  the change. Put the reshape in its own `refactor:` commit, ahead of the
  behavior change.
- **Replacing it:** delete the old one in the same change. Leave no dead path
  "just in case".
- **It is broken:** fix it at the source, not with a guard, retry or cleanup
  step downstream.

## Limits

- Same job means the same knowledge, not code that looks alike. If fitting
  your case in needs a mode flag or a branch on who the caller is, it is a
  different job: keep it separate. Duplication is cheaper than the wrong
  abstraction.
- Build no abstraction for callers that do not exist yet.
- Reshape without asking only inside the code the task already touches, and
  only when no interface that other code depends on changes. Beyond that,
  stop and give the user both options with their cost.
- A reshape keeps behavior the same. List every structural change in your
  final report, including the ones nobody asked for.
- This is engineering, not product scope: keeping one mechanism per job does
  not conflict with `dont-invent.md`.
