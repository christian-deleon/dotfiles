# Personal Gitea (`gitea` MCP server, `gt` CLI)

Applies only where the `gitea` MCP server or `gt` is installed.

- **Personal projects only.** This Gitea is the user's self-hosted server for
  personal repos. Never use it for work, and never treat work repos as living
  there.
- **Netbird only.** The server is reachable only over the user's self-hosted
  Netbird network. If a call times out, refuses the connection, or the host
  does not resolve, the Netbird client is most likely disconnected. Stop and
  tell the user to reconnect Netbird. Do not retry in a loop, switch tools, or
  go looking for another route.
- **The token is the user's own account**, so Gitea's `main` branch protection
  does not apply to agents. Pushing and merging follow `auto-commit.md`.
- **Never web-fetch or curl a URL on the personal Gitea host.** It sits
  behind a login, so those calls only return a login page. When the user
  shares a link (commit, issue, PR, file), parse owner/repo/id from it and
  read it with the Gitea tools (MCP or `gt`) right away.
- **MCP first, `gt` second.** Use the MCP tools by default. Fall back to
  `gt` (Gitea CLI 2.x, which replaced `tea`) when the MCP server lacks the
  operation. Mutations (create, merge, delete, settings, releases) follow `live-mutations.md`.
