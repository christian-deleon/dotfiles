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
  does not stop agents. Work on a branch. Pushing it and opening a pull request
  follow `auto-commit.md`: only when the user asks or the profile allows it.
  Never push to or merge into `main`, except where the project profile's
  `Merge to main:` line says `with push` and the owner gave the merge go.
  A `direct` close-out's local `git push . HEAD:main` updates only the local
  branch; it is not a push to Gitea.
- **Never web-fetch or curl a URL on the personal Gitea host.** It sits
  behind a login, so those calls only return a login page. When the user
  shares a link (commit, issue, PR, file), parse owner/repo/id from it and
  read it with the Gitea tools (MCP or `gt`) right away.
- **MCP first, `gt` second.** Use the MCP tools by default. Fall back to
  `gt` (Gitea CLI 2.x, which replaced `tea`) when the MCP server lacks the
  operation. Mutations (create, merge, delete, settings, releases) follow `live-mutations.md`.
