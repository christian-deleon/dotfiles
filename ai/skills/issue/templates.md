# Issue types and sections

Only a short Context is required. Every other section is optional: use it when
the conversation supplied what it holds, and leave it out otherwise. A repo's
own issue template overrides these.

| Type | Use when | Title shape |
|---|---|---|
| Bug | Something behaves wrong or fails | What's broken, where: "Sync client drops token refresh on 401" |
| Feature | New capability or a change in behavior | What it lets someone do: "Export reports as CSV" |
| Task | Work with no user-visible change: refactor, cleanup, upgrade, docs, tests | The action: "Replace hand-rolled retry loop with backoff helper" |
| Tracking | Parent issue for a split effort | The overall goal: "Migrate auth to OIDC" |

If the repo has a label for the type (`bug`, `enhancement`/`feature`, `chore`,
…), apply it. Don't create one.

## Context

Every issue opens with `## Context`: what came up, where, and why it matters,
in the user's terms. For something just noticed, this may be the whole issue.

## Optional sections

Add a section only when the condition in its row is met. The condition is about
what the conversation holds, not what the type usually has.

| Section | Fits | Use only when |
|---|---|---|
| `## What happens` | Bug | the behavior was seen; quote the exact error or output |
| `## Expected` | Bug | someone said what should happen instead |
| `## Reproduce` | Bug | the steps were run or stated; include the environment details that mattered |
| `## What we know` | any | something was checked: a `file:line`, a command and what it showed, an approach ruled out. A cause goes here only if someone suspected it, and is labeled suspected |
| `## Goal` | Feature, Tracking | the user said what they want to be able to do, or the outcome they want |
| `## Proposed approach` | Feature, Task | the user proposed or settled an approach; alternatives only if they were discussed |
| `## Work` | Task | the user named what changes |
| `## Open questions` | any | the user raised a question and left it open |
| `## Out of scope` | any | the user drew the line |

## Tracking (parent of a split)

A tracking issue holds its Context, the Goal when the user stated one, and the
checklist of children:

```markdown
## Pieces
- [ ] #12 Short title — one line on what it covers
- [ ] #13 Short title — depends on #12
```

Each child of a tracking issue uses the Bug, Feature, or Task type and adds
`Part of #<parent>` at the top.
