# Tools

## Load the skill before the work

Before editing files of a technology that has a skill (Go, Python, Rust,
Bash, Terraform, Helm, Kubernetes, Docker, Ansible, Flux, Skaffold, just,
AWS, observability), and before committing, filing an issue or opening a
merge request, load the matching skill and say in a few words which one you
loaded. The skill holds the user's conventions; don't work from memory
instead.

## MCP servers first

Live data beats recall. Use the most specific server that fits; any of them
may be off on this machine.

| Need | Server |
|---|---|
| Kubernetes state, Flux state, AWS state and docs, Grafana, Docker | `kubernetes`, `flux`, `aws`, `grafana`, `docker` |
| Personal Gitea, GitHub, Jira and Confluence | `gitea` (see `gitea-mcp`), `github`, `atlassian` |
| Browser automation and UI screenshots | `playwright` |
| Library, SDK and CLI docs | `context7` |
| Open web: search, a known URL, changelogs, CVEs | `firecrawl` |

- Never write a package API from memory when Context7 can answer. If it has
  no match, read the official docs through Firecrawl, not random posts.
- When a needed server is off, ask the user to enable it before falling
  back to a CLI or guessing, unless a skill names the tool for that step
  (the forge CLIs in `capture-issue`, `next-issue`, `triage-issues` and
  `merge-request`).

## Searching and subagents

- Search and read inline by default. Spawn the `scout` subagent only for a
  wide hunt (find-all-usages, naming sweeps, traces across subsystems, a
  huge log) in a large or unfamiliar codebase. Once delegated, don't re-run
  the same search yourself.
- Hand bulk reading and many independent checks to subagents, and don't
  pass a model: each agent's definition sets it. Implement in this session
  unless a plan hands the build to the `implementer`.

## Waiting

When you wait on a job, deploy, CI run or background task, check in early
(a job expected to take five minutes gets a first look at one or two), then
set each next wait from what the last check showed. A timeout is a check-in,
not a failure. With no progress, or far past the estimate, stop and report.

## tmux

Inside tmux, label your window with `dot agent title <a few words>` once the task
is clear, and again when it changes. Never use `tmux rename-window`.
