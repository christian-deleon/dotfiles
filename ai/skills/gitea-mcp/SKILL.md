---
name: gitea-mcp
description: Personal self-hosted Gitea via `gitea` MCP or `gt` CLI (personal repos only, never work; Netbird-only). Never web-fetch or curl Gitea URLs; on timeout tell the user to reconnect Netbird instead of retrying. Use for personal Gitea repos, issues, PRs, or URLs. Reads free; mutations follow `live-mutations`.
---

# Personal Gitea (`gitea` MCP server, `gt` CLI)

Applies only where the `gitea` MCP server or `gt` is installed.

This server is the user's self-hosted Gitea instance for **personal projects only**. Never use it for work, and never treat work repos as living there.

The most common failure modes are trying to `webfetch` or `curl` a Gitea URL (it sits behind a login and only returns a login page) and retrying in a loop when the Netbird VPN is disconnected.

## Rules

- **Personal projects only.** Never query or write work repos here.
- **Netbird only.** The server is reachable only over the user's self-hosted Netbird network. If a call times out, refuses the connection, or the host does not resolve, the Netbird client is most likely disconnected. Stop and tell the user to reconnect Netbird — do not retry in a loop, switch tools, or go looking for another route.
- **Never web-fetch or curl a URL on the personal Gitea host.** When the user shares a link (commit, issue, PR, file), parse `owner`/`repo`/`id` from it and read it with the Gitea tools right away.
- **MCP first, `gt` second.** Use the `gitea` MCP tools by default (`<scope>_read` and `<scope>_write` select their operation with `method`). Fall back to `gt` (Gitea CLI 2.x, which replaced `tea`) only when the MCP server lacks the operation.
- **Mutations follow `live-mutations`.** Reads (list, get, search, diff, status) are free. Any write (create, update, merge, delete, close, labels, releases, settings) requires explicit per-action authorization in the current conversation.
- **Use Gitea's own features, not prose.** Issue dependencies are native: read them with `issue_read` (`get_blocked_by`, `get_blocking`) and set them with `issue_write` (`add_dependency` / `remove_dependency`). When an issue must wait on another, add the dependency; do not just write "depends on #n" in the body. Likewise prefer labels, milestones, assignees, and branch links over describing them in text.
