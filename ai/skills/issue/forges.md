# Find the forge and the tool

Shared by the `issue`, `next-issue`, `merge-request` and `closeout` skills.

```bash
git remote -v
```

- Use `origin` by default. If there is also an `upstream`, or several remotes
  on different hosts, and it is unclear where the work belongs, ask one
  question.
- Parse the host and `owner/repo` from the URL (SSH `git@host:owner/repo.git`,
  `ssh://git@host:port/owner/repo.git`, or HTTPS; GitLab may nest
  `group/subgroup/repo`). No remote: stop and say so; don't create the repo.

Match the host against what is installed and logged in. Check, don't assume:
a self-hosted host name tells you nothing until a CLI claims it.

| Forge | Detect | Tool |
|---|---|---|
| GitHub (github.com or Enterprise) | host is `github.com`, or listed in `gh auth status` | `gh` |
| Gitea / Forgejo | `gt auth status --host <host>` shows an account | the `gitea` MCP server if this session has it (per the `gitea-mcp` skill), else `gt` |
| GitLab (gitlab.com or self-hosted) | host is `gitlab.com`, or listed in `glab auth status` | `glab` |

If no CLI claims the host, stop and tell the user which login to run
(`gh auth login`, `gt auth login --host <host>`,
`glab auth login --hostname <host>`). Never fall back to raw API calls or go
looking for tokens. If the Gitea host doesn't respond, follow the
`gitea-mcp` skill: tell the user to reconnect Netbird and stop.
