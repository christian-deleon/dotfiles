# Find the forge and run tracker operations

Shared by `capture-issue`, `next-issue`, `triage-issues`, `merge-request` and
`closeout`.

## 1. Detect the forge, repo and tool

```bash
git remote -v
```

- Use `origin` by default. When `upstream` or another host remote also exists
  and it is unclear where the work belongs, ask one question.
- A project profile's `Issues:` line (`dot project profile`) wins over the git
  remote when it names a different tracker repo.
- Parse the host and `owner/repo` from the URL (SSH `git@host:owner/repo.git`,
  `ssh://git@host:port/owner/repo.git`, or HTTPS; GitLab may nest
  `group/subgroup/repo`). No remote: stop and say so; never create a repo.

Match the host against what is installed and logged in. Check rather than
guessing from the hostname:

| Forge | Detect | Tool |
|---|---|---|
| GitHub (github.com or Enterprise) | host is `github.com`, or listed in `gh auth status` | `gh` |
| Gitea / Forgejo | `gt auth status --host <host>` shows an account | the `gitea` MCP server when enabled in this session (per `gitea-mcp`), else `gt` |
| GitLab (gitlab.com or self-hosted) | host is `gitlab.com`, or listed in `glab auth status` | `glab` |

If no CLI claims the host, stop and tell the user which login to run
(`gh auth login`, `gt auth login --host <host>`,
`glab auth login --hostname <host>`). Never fall back to `curl`, raw HTTP API
tokens, or web-fetching tracker URLs. If the personal Gitea host times out or
does not resolve, follow `gitea-mcp`: tell the user to reconnect Netbird and
stop.

## 2. Always paginate lists completely

Default page sizes (often 30 or 50) silently drop older issues, labels and
milestones.

- **`gh`:** pass `--limit 1000` on `gh issue list`, `gh pr list`, and
  `gh label list`; pass `--paginate` on `gh api`.
- **`gt`:** pass `--limit 1000`.
- **`glab`:** pass `--per-page 100` and keep incrementing `--page 1, 2, …`
  while a full page of 100 comes back.
- **`gitea` MCP:** Gitea caps every page at its server limit (often 50)
  whatever `per_page` asks for, and gives no total or next-page cursor.
  Request `page: 1, 2, 3, …` until a page comes back empty; never stop because
  a page returned fewer items than requested.

## 3. Read operations

| Need | `gh` | `gt` | `glab` | `gitea` MCP |
|---|---|---|---|---|
| Labels | `gh label list -R [host/]owner/repo --limit 1000 --json name,description` | `gt label list --host <host> -R owner/repo --limit 1000` | `glab label list -R owner/repo --per-page 100 --output json` | `label_read` (`list_repo_labels`), paged |
| Milestones | `gh api "repos/<owner>/<repo>/milestones?state=all&per_page=100" --paginate` | `gt milestone list --host <host> -R owner/repo` (check `--help`) | `glab api "projects/<url-encoded-path>/milestones?per_page=100"` | `milestone_read`, paged |
| List / search issues | `gh issue list -R [host/]owner/repo --state <open\|all> --limit 1000 [--search "<q>"] --json number,title,state,createdAt,updatedAt,labels,assignees,milestone,blockedBy,blocking,url` | `gt issue list --host <host> -R owner/repo --state <open\|all> --kind issues --limit 1000 [--search "<q>"] --json number,title,state,created_at,updated_at,labels,assignees,milestone,url` | `glab issue list -R owner/repo [--all] [--search "<q>"] --per-page 100 --output json` | `issue_read` (`list_issues`, `type: issues`), paged |
| Read one issue + comments | `gh issue view <n> -R [host/]owner/repo --comments` | `gt issue view <n> --host <host> -R owner/repo --comments` | `glab issue view <iid> -R owner/repo --comments` | `issue_read` (`get_issue`, `get_issue_comments`) |
| Read dependencies | `blockedBy` / `blocking` on `gh issue list` or `gh issue view --json blockedBy,blocking` | check `gt issue view --help` | `glab api "projects/<url-encoded-path>/issues/<iid>/links"` | `issue_read` (`get_blocked_by`, `get_blocking`) |

JSON field names vary slightly across CLIs: `gh` uses `createdAt` and
`labels[].name`; `gt` uses `created_at` and `labels[].name`; `glab` uses `iid`,
`created_at`, `web_url`, and string `labels`.

## 4. Write operations

Always write issue and comment bodies to a temp file outside the repo (the
session scratch directory when available) and pass by file where the CLI
supports it — never shell-quote multi-line Markdown inline.

| Action | `gh` | `gt` | `glab` | `gitea` MCP |
|---|---|---|---|---|
| Create issue | `gh issue create -R [host/]owner/repo --title "<t>" --body-file <f> [--label a,b] [--milestone "<m>"] [--assignee u] [--blocked-by n1,n2]` | `gt issue create --host <host> -R owner/repo --title "<t>" --body-file <f> [--label a,b] [--assignee u]` | `glab issue create -R owner/repo --title "<t>" --description "$(cat <f>)" [--label a,b] [--milestone "<m>"] [--assignee u] --yes` | `issue_write` (`create`) |
| Edit issue (body, title, labels, milestone) | `gh issue edit <n> -R [host/]owner/repo [--title "<t>"] [--body-file <f>] [--add-label a] [--remove-label b] [--milestone "<m>" \| --remove-milestone]` | `gt issue edit <n> --host <host> -R owner/repo …` (check `--help`) | `glab issue update <iid> -R owner/repo [--title "<t>"] [--description "$(cat <f>)"] [--label a] [--unlabel b] [--milestone "<m>"]` | `issue_write` (`update`) |
| Comment | `gh issue comment <n> -R [host/]owner/repo --body-file <f>` | `gt issue comment <n> --host <host> -R owner/repo --body-file <f>` | `glab issue note <iid> -R owner/repo -m "$(cat <f>)"` | `issue_write` (`add_comment`) |
| Close / reopen | `gh issue close <n> -R [host/]owner/repo --reason <completed\|"not planned"> [--comment "$(cat <f>)"]` / `gh issue reopen <n> -R [host/]owner/repo` | `gt issue close <n> --host <host> -R owner/repo [--comment "$(cat <f>)"]` / `gt issue reopen …` | `glab issue close <iid> -R owner/repo` / `glab issue reopen <iid> -R owner/repo` | `issue_write` (`update`, `state: closed\|open`) |
| Create milestone | `gh api repos/<owner>/<repo>/milestones -f title="<t>" -f description="<d>"` | `gt milestone create --host <host> -R owner/repo …` (check `--help`) | `glab api "projects/<url-encoded-path>/milestones" -f title="<t>" -f description="<d>"` | `milestone_write` (`create`) |
| Record "A is blocked by B" | `gh issue create --blocked-by <B>` or `gh issue edit <A> -R [host/]owner/repo --add-blocked-by <B>` (`--remove-blocked-by <B>` to drop) | check `gt issue --help` | `glab api "projects/<url-encoded-path>/issues/<A>/links" -f target_project_id=<id> -f target_issue_iid=<B> -f link_type=is_blocked_by` (if supported by tier; else prose + note) | `issue_write` (`add_dependency` / `remove_dependency`, `dependency_type: blocked_by`, `issue_number: A`, `related_issue_number: B`) |

Check `<tool> <subcommand> --help` whenever a flag is rejected; CLI versions
drift.
