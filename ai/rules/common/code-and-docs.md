# Code comments and docs

Comments and docs carry what the code, types, tests and names can't:
rationale, invariants, non-obvious constraints, rejected alternatives,
sharp edges.

- Before writing or keeping a comment, ask whether a senior engineer would
  miss real information without it. If not, leave it out. Prefer clearer
  names, types and structure over more prose.
- Never write: process notes ("phase 2", "added as part of…"), history
  ("moved from", "formerly", which git already records), restatements of the
  next line or the identifier, IMPORTANT/NOTE padding, or "update:" layers on
  stale text. Replace or delete stale text instead.
- Doc comments on public items stay dense: purpose, invariants, real edge
  cases. Private code usually gets none.
- Net-new prose in a diff has to earn its place. Strip banned comments in
  files you touch, but don't rewrite prose outside the task.

```
// BAD: Phase 2 — wire the healer
// GOOD: QuestDB is append-only; skip positions the synthesis pass already
//       fixed or the next heal re-synthesizes before the append is visible.
```

## README and AGENTS.md

`README.md` is for people: what the project is, why, how to install and use
it. `AGENTS.md` is for agents: constraints that change their behavior
(conventions, gotchas, the checks to run before claiming done). Never write
one as a copy of the other; each fact has one home and the other file
points to it. Write `AGENTS.md` only when real agent constraints exist, and
keep it short. Load the `agents-md` skill to create, restructure or audit
one.
