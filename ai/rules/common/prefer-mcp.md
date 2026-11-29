# Prefer MCP servers when one fits

MCP servers return live, authoritative data. Prefer them over CLI suggestions,
web scraping by hand, or training-data recall whenever one matches the task.

## Pick the right server (most specific first)

**Domain / live systems** (use these before general docs or web tools):

| Need | Server |
|---|---|
| Kubernetes cluster state (pods, logs, events) | `kubernetes` |
| Flux GitOps state and reconcile ops | `flux` |
| AWS account state *and* AWS docs/skills | `aws` |
| Grafana dashboards / observability | `grafana` |
| Docker engine / containers | `docker` |
| Personal self-hosted Gitea repos, issues, PRs (see `gitea.md`) | `gitea` |
| Jira and Confluence (issues, pages, search) | `atlassian` |
| Browser automation / UI screenshots | `playwright` |

**General knowledge** (only when no domain server covers it):

| Need | Server |
|---|---|
| Library/SDK/framework API docs and examples (npm, PyPI, Go modules, etc.) | `context7` |
| Plain web search, reading one static page (changelogs, CVEs, blogs, READMEs) | the harness's built-in web search / fetch |
| JS-rendered or bot-blocked pages, exact page text, site maps / crawls, PDFs, structured data | `firecrawl` |

Firecrawl is paid per credit, so it is the fallback for the open web, not the
default. Use it when a built-in fetch comes back empty, blocked, or summarized
where you need the exact text, or when the harness has no built-in web tool.

## Rules of thumb

1. **Never invent package APIs from memory** when Context7 (or a domain docs server) can answer. Hallucinated method names are the common failure mode.
2. **Context7 is for packages; built-in web tools and Firecrawl are for the open web.** Do not use either web tool as a first-line substitute for library docs, and do not use Context7 for general news or arbitrary URLs.
3. **If Context7 misses a library** (empty/wrong index), fetch the *official* docs URL — not random blog posts — with the built-in fetch first, Firecrawl if that fails.
4. **AWS docs** go through the `aws` server's documentation tools when available, not Context7 or Firecrawl.

## Live systems: read free, mutate only when authorized

Domain servers often expose write tools. Prefer them for **reads**; for
**mutations**, follow `live-mutations.md` — explicit per-action authorization
in the current conversation. Availability is not permission.

## Disabled servers

Each machine's dotfiles profile decides which of these servers are on, so any of them can be missing on this host. If a needed server is unavailable, **ask the user to enable it** before falling back to Bash/CLI or guessing. If Firecrawl is out of credits, say so and stay on the built-in web tools; do not retry it.
