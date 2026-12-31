# Recall

`dot recall` searches what a project has written down, by words and by meaning: issues and merge requests with their comments and reviews, the conversations held in its folders with Claude Code, Grok, OpenCode, Antigravity and Topsoil (terminal and desktop apps alike), commits, docs, agent notes and code. Options are in `dot recall <command> --help`; this page covers what help does not.

```bash
dot recall                                             # search as you type (see Browsing)
dot recall search "why did we stop caching sessions"   # best entry per ticket, conversation, commit, doc
dot recall search -c code "where retries are capped"   # code only when asked for
dot recall search -n 200 --json "retries"              # a long list, for a script or an agent
dot recall search --mine --since 2026-01-01 "naming"   # only what you typed
dot recall issue 42                                    # what it links to, what came later, what came before
dot recall similar                                     # existing code closest to what this branch adds
dot recall status                                      # what is indexed, and how old it is
```

It runs only on profiles with the `recall` item, today `omarchy-personal`: the embedding model wants a graphics card, and the background refresh is a systemd timer. Elsewhere the command says it is not installed, and agents are not told about it.

## Browsing

`dot recall` on its own opens [fzf](https://github.com/junegunn/fzf) on the current project. `dot recall search` without a question does the same and takes the usual options, so `dot recall search -c code` browses code.

- **Type** to search. Entries that contain what you typed come first, newest first, with undated ones such as docs on top; entries that only resemble it in meaning fill the rest of the list. It holds 200 (`-n` changes that), and the preview shows the selected one at the matching spot.
- **Tab** freezes those results and filters them by their letters, in fzf's [search syntax](https://github.com/junegunn/fzf#search-syntax): `issue open 'postgres !closed`. Tab again goes back to the question.
- **Enter** opens the entry read-only in Neovim, or in `$EDITOR` without it; closing it returns to the list. **Esc** leaves.

Without a terminal, as when an agent runs it, `dot recall` prints its menu.

## Covering a project

Run `dot recall init` in it. That adds the project and indexes it: about a minute for a small one, a quarter of an hour for one with thousands of commits and conversations.

`init` also looks for the other folders the project was worked on from, because that is where its older conversations are filed. It goes through the folder of every conversation on this machine and adds those that are:

- another clone of the repository, by its origin;
- gone, but noted by Grok with the same remote, or on a commit this repository has. That finds a project that moved between folders, or between forges.

It prints each one. A folder that is gone and only shares the project's name is printed and not added.

Run it again whenever something changes; it only ever adds:

| Case | Do |
|---|---|
| The project moved to another folder | `dot recall init` in the new one; the old one's conversations stay |
| A second clone | `dot recall init` in it joins it to the project |
| An old folder it could not recognize | `dot recall init --folder ~/old/widget` |
| Another repository that is part of the project | `dot recall init --repo acme/widget-db` |

The settings are in `agent-files/projects/<name>/recall.yaml`, committed there and unpushed, and can be edited by hand:

```yaml
checkout: ~/code/widget                # origin's default branch there gives commits, docs and code
repos: [acme/widget, acme/widget-db]   # trackers on origin's forge; a bare #12 is the first one's
folders: [~/old/widget]                # other folders its conversations were held in
```

Origin has to be on Gitea (read with `gt`) or GitHub (`gh`), logged in.

## Projects stay apart

Every project has its own export, index and search server, and the current folder picks the project, the deepest one when they are nested; outside all of them a search stops with an error. `-p <name>` is the only way to ask another one. A conversation belongs to the project whose folder it was held in, whatever it was about.

## How it stays current

`dot-recall.timer` refreshes all projects every 15 minutes. A refresh writes a new export beside the live one, moves over only what differs, and embeds that. If any source fails (a forge out of reach, say) nothing changes and the next run catches up; a search warns when the index is over a day old.

- **Commits and code** are as new as the checkout's last `git fetch`. The refresh never fetches: over SSH that could raise a 1Password prompt in the background.
- **Conversations are never removed**, so they outlive the harnesses' own compaction and clean-up of old transcripts. The export is the only copy then: it is in `~/.local/share/dotfiles/recall/<name>/`, readable only by you.
- **Secrets** that look like keys, tokens or passwords are replaced with `[REDACTED]`. That goes by pattern, so treat the folder as private all the same.
- **Left out:** tool calls and their output, subagents, commit-message sessions, lock files and fixtures.

The search server (`recall/server.mjs`) starts with the first search and ends itself after half an hour without one. It is ours because QMD's own returns at most 20 matches. A search gives up after 60 seconds; `server.log`, beside the export, records when each one arrived and ended, how many were running and the machine's load.

### Where conversations come from

| Harness | Read from |
|---|---|
| Claude Code | `~/.claude/projects` |
| Grok, terminal | `~/.grok/sessions`, and `~/.grok/agent-host` for newer versions |
| Grok Build desktop (formerly Cursor), shown as `grok-desktop` | `~/.grok/agent-host-daemon` |
| OpenCode, terminal and desktop | `~/.local/share/opencode/opencode.db` |
| Antigravity | `~/.gemini/antigravity-cli` |
| Topsoil | `~/.topsoil/sessions` and `~/.topsoil/scopes/*/sessions` |

These formats are private to each harness and change without notice. When conversations turn up with your prompts and no answers, the harness has probably moved them: fix its reader in `talks.py`.

## Reading the results

`dot recall search "<question>"` favors entries that contain the words, in that order next to each other, but does not sort by date, because the best answer may be an old one. A question nobody wrote down word for word is ranked by meaning alone.

A search always returns its closest matches, relevant or not; the score cannot tell. Open the entry before relying on it. In `dot recall issue`, links and blockers are facts from the tracker, while later and earlier work is found by likeness. Milestones that later tickets belong to are listed with everything open in them, because the ticket that undoes your work may share no words with it.

## Duplicate code

`dot recall similar` takes each function and type the current branch adds, committed or not, and
lists the three closest pieces of existing code in the same language, outside tests. It is meant to
be read by someone who then opens both: it always has a closest match, so most lines are noise. It
sees existing code as of the last refresh, so two copies inside one unmerged branch do not find
each other. The reviewer subagent runs it.

## Agents

`dot project where`, which Claude Code and Grok get at session start, says when recall is on. The `tools` rule then has agents brief a ticket before planning it, and `/next-issue` leads with what could change, replace or conflict with it. In a sandbox recall is not available.
