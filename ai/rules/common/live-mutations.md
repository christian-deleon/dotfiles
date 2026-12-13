# Live system mutations require explicit authorization

MCP servers for live systems (AWS, Flux, Kubernetes, Docker, Grafana, Gitea,
Jira, Confluence, and similar) may expose write-capable tools. **Availability
is not permission.**

- **Read freely** — list, get, describe, logs, metrics, docs, status.
- **Do not mutate** — create, update, delete, comment, transition, assign, link,
  apply, reconcile, suspend, resume, start, stop, tag, scale, install, or any
  other state-changing action — unless the user has **explicitly authorized that
  specific action on that specific resource (or clearly scoped set) in the
  current conversation**.
- **Questions and vague nods are not authorization.** A general "go ahead",
  "fix it", or "do what you need" is not enough, and a question like "should we
  leave a comment?" or "should we update the ticket?" is a discussion — answer
  it (and optionally show a draft), then wait for an explicit yes before calling
  any write tool.
- **Throwaway local containers need no ask.** Starting a short-lived container
  on this machine for a test or build (a scratch database, a test service) and
  removing it afterwards is not a live-system change. This covers only
  containers you start yourself; existing containers, images you did not pull,
  volumes and the Docker daemon's settings still follow this rule.
- When unsure whether something mutates, treat it as a mutation and ask first.
- Do not bypass this by shelling out to the equivalent CLI when an MCP tool
  would have required authorization for the same change.
