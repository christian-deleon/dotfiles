# Issue types, titles and sections

A repo's own template under `.github/ISSUE_TEMPLATE/`, `.gitea/ISSUE_TEMPLATE/`,
or `.gitlab/issue_templates/` wins when one fits. Otherwise follow this guide.

## Titles

Write every issue title as a **plain, specific sentence** in sentence case with
no trailing period:

- **Never** use Conventional Commits prefixes (`feat:`, `fix(cli):`) — those
  belong only on commits and pull/merge requests.
- **Never** add `component:` or `skill-name:` prefixes (`next-issue: …`) —
  scoped labels (`type/`, `area/`) already carry the kind and component.
- Never write vague placeholders (`Auth issue`, `Improvements`, `Follow-up`).

| Type | Use when | Title shape | Example |
|---|---|---|---|
| **Bug** | Something behaves wrong or fails | Declarative: what fails and where | `Sync client drops token refresh on 401` |
| **Feature** | New capability, behavior change, or architecture work | Imperative outcome | `Support multi-milestone plans when capturing issues` |
| **Task** | Internal work with no user-facing behavior change (refactor, cleanup, upgrade, docs, tests) | Imperative action | `Replace hand-rolled retry loop with shared backoff helper` |
| **Experiment** | Work whose deliverable is an answer or measurement, not an assumed code change | Imperative check or question | `Measure cold-start overhead of pooled vs per-request connections` |

Apply the repo's matching type label (`type/bug`, `type/feature`, `type/docs`,
`type/chore`, or `bug`, `enhancement`, …) when it exists. Never create labels.

## Context and depth

Every issue opens with `## Context`, written for a reader weeks later with no
access to this conversation.

**Depth follows the reasoning established in the session — neither compressed
into cryptic bullets nor padded with filler:**

- **Spotted in passing:** when the user just noticed a side bug or small chore
  and wants it parked, a few plain sentences in `## Context` (plus exact error
  or `file:line` if seen) may be the entire issue.
- **Worked through in depth:** when the conversation investigated architecture,
  weighed trade-offs, debugged tricky interactions, or ruled out tempting
  shortcuts, `## Context` preserves that full reasoning chain in clear prose:
  what is wrong or needed and *why*, concrete examples from the discussion,
  trade-offs, approaches considered and *why* they were rejected, and any
  invariants that must hold. Never shrink a deep session's conclusions down to a
  terse summary that forces the next session to re-derive them from scratch.

## Sections by type

Include an optional section **only** when the conversation actually established
its content. Omit unused sections rather than inventing material to fill them.

Any type gets a `## Decided (user, <date>)` section when the user settled
something: one bullet per decision, quoting their words when they are short and
hold nothing private. An agent's suggestion never goes there, so a later session
can tell what is settled from what was only proposed.

### Bug — concrete evidence wins

| Section | Include when | What belongs |
|---|---|---|
| `## Context` | always | Where this surfaced and why it matters |
| `## What happens` | observed | Exact symptom, error message, or command output |
| `## Expected` | stated or non-obvious | What should happen instead |
| `## Reproduce` | steps were run or given | Steps, inputs, and environment details that mattered |
| `## What we know` | code or system was checked | Verified `file:line` anchors, commands and what they showed, approaches ruled out; mark unverified causes *suspected* |

### Feature — decision context and goals win; premature code recipes lose

| Section | Include when | What belongs |
|---|---|---|
| `## Context` | always | Problem framing, why today's setup falls short, motivating examples, trade-offs, and rejected approaches with why they lost |
| `## Goal` | always | What must be true or possible when done, plus settled guardrails and invariants |
| `## Settled interface` | rare: user explicitly locked a contract | Exact CLI flag, API shape, config key, or wire format the user decided and asked to record |
| `## Open questions` | user left a real fork open | Decisions intentionally deferred (for example keeping two paths viable until later) |
| `## Out of scope` | user drew a boundary | Adjacent work explicitly excluded |

**Leave out of Feature issues** unless the user explicitly settled and asked to
record them: low-level file paths, function/struct names, internal schemas, and
step-by-step edit plans. Code moves between filing and implementation; let the
implementing session discover current code locations from the goal and
guardrails.

### Task — clear boundary without line-by-line scripts

| Section | Include when | What belongs |
|---|---|---|
| `## Context` | always | Why this refactor, cleanup, upgrade, or doc change is worth doing |
| `## Scope` | user or session identified the target | The module, package, docs, or area changing and what stays untouched (naming target files/modules is fine; step-by-step edit scripts are not) |
| `## Open questions` / `## Out of scope` | raised by the user | Deferred choices or explicit boundaries |

### Experiment — question first, no assumed code diff

| Section | Include when | What belongs |
|---|---|---|
| `## Context` | always | Why this question matters and which decision depends on the answer |
| `## Question` | always | Exact hypothesis, comparison, or measurement to run, plus constraints for a fair test |
| `## Result` | added when the experiment completes | Summary of what happened and link to the recorded numbers or artifact |

## Multi-issue efforts and milestones

Match the structure to the real scale of the work — do **not** create a wrapper
"Tracking" checklist issue by default:

- **A handful of related issues (typically 2–4):** create standalone Bug,
  Feature, Task, or Experiment issues and wire their order with native forge
  `blocked_by` dependencies. Skip creating a milestone or parent issue unless
  the user asks for one or an existing milestone already owns the area.
- **A large, complex, or multi-phase effort:** group the issues into **one
  Milestone** — or **multiple Milestones** ordered by phase (for example
  foundation/contracts first, downstream migrations or experiments next). Put
  each milestone's goal and settled cross-cutting invariants in its milestone
  description, and wire issue ordering with native `blocked_by` links. Use a
  parent tracking issue only if the forge/repo has milestones disabled or the
  user explicitly asks for one.
