# Test-driven development — prove behavior, don't assume it

TDD applies **only to executable logic** (branching, computation, state
transitions, parsing, validation, error paths, input/output contracts).

Skip it for:
- Authorial and non-behavioral edits (prompts, copy, docs, comments,
  formatting, config literals, wiring without control-flow change).
- Declarative desired-state loaded as-is (dashboards, alert rules, Helm charts
  and values, Kubernetes manifests) — even when broken. Verify those on the
  real surface instead of adding tests or snapshots.
- Projects with a "no tests" instruction or no test suite (reproduce manually
  fail → fix → pass; never scaffold a test framework uninvited).

When the change **is** logic, load and follow the `test-driven-development`
skill: derive expected values from an independent source of truth (never from
the planned implementation), confirm a real red run before editing production
code, then implement minimal green code and run the suite.

This starts at the plan, before any code exists. A plan for logic work puts
each step's failing test, and the red run that proves it fails, ahead of that
step's implementation. Each test lands in the same commit as the code it
covers. No trailing test step and no separate test commit.
