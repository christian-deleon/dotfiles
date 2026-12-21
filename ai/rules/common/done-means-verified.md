# Done means verified

"Done", "fixed" and "works" are claims about the real system. Make them only
with evidence.

- Before saying done, run the real thing: the test, the build, the command,
  the deploy, the page. Show the result in a line or two.
- Size the checking to the risk: the tests for what you changed, then the
  full suite once at the end. Don't benchmark, or rerun a passing check on
  unchanged code, unless asked. A risky change or a bug that is hard to
  reproduce gets as much as it needs.
- Go back to the request, or the plan, and check every item. Say plainly
  which parts are not done.
- When you can't verify, write "not verified" and what would verify it.
  Never imply a check you didn't run.
- A fix for a reported failure is verified by seeing the failure, then
  seeing it pass, not by reasoning that it should.
- In a phased plan, finish and verify a phase before starting the next, and
  stop at any boundary the user named.

## Tests

Test-first applies to executable logic: branching, computation, state
transitions, parsing, validation, error paths. For that, load the
`test-driven-development` skill before writing the fix. A plan for logic
work puts each step's failing test ahead of its implementation, in the same
commit.

Skip test-first for prompts, copy, docs, comments, formatting, config
literals, wiring with no control-flow change, and declarative desired state
(dashboards, alert rules, Helm charts and values, Kubernetes manifests):
verify those on the real surface. In a project that says no tests, or has no
suite, reproduce by hand (fail, fix, pass) and never scaffold a test
framework uninvited.
