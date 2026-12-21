---
name: onboard
description: Fit a project to the user's agent setup — study it, then draft its project profile (kind, issue and merge policy, tracker, shared resources) plus any project-side skills or gates and, outside work projects, the forge labels, and write only after approval. Use for /onboard, 'onboard this project', 'set this project up for my agents'.
argument-hint: "[what to revisit]"
disable-model-invocation: true
user-invocable: true
---

# /onboard — record how this project works with the agent setup

The user's skills are generic: `/capture-issue`, `/closeout`
and the rest behave the same in every project until a project says otherwise.
`/onboard` studies one project and writes down what is different about it: who
reads its issues, whether work may land on main directly, what its sessions must
not collide on. The result is the
project profile, a file of its own that the skills read with `dot project profile` when
they need it, plus any project-side additions the user approves. It stays out of
`AGENTS.md`, which every session loads.

Re-run it to revisit a project; `$ARGUMENTS` can name what changed. A re-run
compares as well as studies: the skills may have changed since the last run and
now suggest more, or different, setup than what was applied (step 4).

The most common failure is inventing policy: guessing that a project allows
direct merges, or making up resource names. Ask what you cannot see. The second
is writing before the user has seen the draft. The third is copying private
details into a public file. The fourth is changing a work project's own files.

## 1. Where the profile lives

A **work** project's files are never changed: everything `/onboard` writes goes
to `~/.dotfiles/agent-files/projects/<project>/profile.md`, whatever the
project's `AGENTS.md` is. `<project>` is the project root's name, the
directory holding the shared git dir (`git rev-parse --git-common-dir`), the
name `dot project` uses. Commit it inside the submodule; never push it. The kind
is settled in step 3, so until then plan for both rows that could apply.

For every other kind:

| Finding | Write the profile to |
|---|---|
| `AGENTS.md` is tracked in the repo (`git ls-files AGENTS.md`), or the repo has none | `.agents/profile.md` in the repo. It is a change to the project, made the way the project takes changes. |
| `AGENTS.md` is a symlink into `~/.dotfiles/agent-files/projects/<name>/` (a `dot project` overlay) | `profile.md` beside the overlay's `AGENTS.md`, never the project. Commit it inside the submodule, which is its own repository; never push it. |
| Only a `CLAUDE.md` | Ask before touching anything; the user may want it migrated to `AGENTS.md` first. |

`dot project profile --path` shows a profile that already exists. If `dot project profile` says
the profile is still a `## Project profile` section of `AGENTS.md`, move it into
the file above and delete the section from `AGENTS.md`, as part of the draft the
user approves.

## 2. Study the project (read-only)

- **Instructions and docs:** `AGENTS.md`, `README`, `CONTRIBUTING`, issue and
  merge-request templates, CI configuration.
- **Forge:** the remote, the tool that claims it (see `capture-issue`), and
  the repository's visibility (`gh repo view --json visibility`, the Gitea or
  GitLab equivalent). Public visibility means `Kind: public`.
- **Merging:** protected branches, required reviews, a merge-request skill or
  documented review process. Any of these means `Merge to main: review-required`.
- **Project skills** (`.agents/skills/`, `.claude/skills/`, `.opencode/`,
  `.grok/`): which push main, which open merge requests.
- **Shared resources:** what two worktrees could collide on: deploy targets and
  dev clusters, databases, fixed ports, emulators, external accounts. Look at
  deploy recipes, compose files, skaffold, scripts. Also list every claim name
  the code already uses: `git grep -nE 'hold_claim|require_claim|dot agent claim
  (take|check)'`. A name the code uses but the profile lacks turns that lock
  off without a word.
- **Tracker:** priority and severity labels, milestones. Once the kind is known
  (step 3), and unless it is `work`, compare the forge's labels with
  [the label convention](labels.md). On a work project, leave labels alone.
- **Checks:** what must pass before work is done (justfile, Makefile, package
  scripts, CI). `/closeout` runs what `AGENTS.md` names.
- **Branch naming:** `git branch -a` and recent history.

## 3. Ask what you cannot see

One batch of questions, each with your best guess as the first option:

- Kind: personal, work, or public. A self-hosted remote does not tell you which.
- Whether direct merges to main are allowed, if nothing documents it.
- Limits on the jobs spawned sessions get (for example "never the small
  job"), or none to use the `wtc` skill's table.
- Which shared resources need claims, and whether to gate them.
- How a new effort should start: issue and branch, a local branch only, or only
  on request. Guess `branch` for a personal project, `on request` for work and
  public ones.
- Whether sessions may push their work branch and open a merge request without
  asking. Guess `ask`.

## 4. Draft everything, write nothing yet

The profile block:

```markdown
# Project profile
- Kind: personal | work | public
- Issue drafts: direct | review
- Merge to main: direct [, with push] | review-required (<how: e.g. the merge-request skill>)
- Issues: <where they live>; priority: <what marks it>[; agents: <label>, <account>][; own work: assigned to <login>, names the branch]
- Models: <job limits | the wtc skill's table>
- Shared resources: <name>, <name>, ... | none; gate: <entry point | none>
- Branch naming: <pattern>
- New work: issue and branch | branch | on request
- Publish work: ask | auto
- Deploy: <the skill or recipe that deploys and verifies | none>
- Onboarded: <date>, dotfiles <short sha of ~/.dotfiles HEAD>
```

`Shared resources:` is where `dot agent claim define` reads the claim names: the
real names, comma-separated, up to the first `;`, which starts the gate. Each
name is one word, with no placeholders: `deploy/api, deploy/web`, never
`deploy/<service>`. Notes about a resource go after the `;`: a note in
parentheses before it splits at its commas and drops the name with it. An in-repo profile is read from the default branch, so a
change takes effect once it is merged there.

`New work:` is how a session in a detached `wtc` folder starts a new effort once
it is clear (the `git-flow` rule): `issue and branch` files the
issue, then creates the branch; `branch` creates just a local branch; `on
request` only offers. Both of the first two act without asking. An explicit
commit, push, or merge-request ask (`/merge-request`, or the same ask in words) is the agreement
to create the branch even when the line is `on request` or there is no profile.
`Publish work: auto` lets sessions push their work branch and open its merge
request without asking (the `boundaries` rule); `ask` keeps both behind the
user's go.
`Issue drafts: direct` only for a personal project that is not public. `with
push` makes the merge go cover a fast-forward push of main and deleting the
pushed work branch. `agents:` names the label and account through which an
agent service takes issues; `own work:` says how the owner's own work is
tracked, which `wtc` and `capture-issue` then follow.

Then any project-side additions, each with a one-line reason:

- A gate in the deploy entry point, for example in a just recipe:

  ```bash
  dot agent claim check deploy/api || { echo "take it first: dot agent claim take deploy/api" >&2; exit 1; }
  ```

- Changes to the project's own skills: a deploy skill that takes and frees its
  claims.
- A short "before claiming done" checks line in `AGENTS.md`, if it has none.
- Unless the kind is `work`, the label rows from [labels.md](labels.md): keep,
  rename, create, and deletions to tick.

On a work project, leave out every addition that changes the project's files
or its forge (skills, gates, the checks line, labels). List the ones you would
have suggested, so the user can raise them by the project's own process.

Show the whole draft and wait.

**When the project was onboarded before** (`dot project profile` prints a profile), draft
from scratch as above, as if it were new, then compare the draft with what is in
place: the profile, the claim names (`dot agent claim define` prints them), the deploy
gate, and (unless the kind is `work`)
the forge's labels against [labels.md](labels.md). If the profile's
`Onboarded:` line names a dotfiles commit, `git -C ~/.dotfiles log --oneline
<sha>..HEAD -- ai/skills ai/rules cli/src/dotcli` lists what changed in the skills
since. Show only the differences, each with a one-line reason:

- what the skills now ask for that is missing (a new field, a new
  location for the profile);
- project facts that changed (a new deploy target, a renamed skill, a new check);
- setup applied before that the skills no longer recommend.

On a personal or public project, every `status/` label still on the forge is
one of those rows: offer each for deletion, even when an earlier onboard
created it and the user approved that. An earlier approval is not a decision
to keep it. Delete only the ones they tick this time
([labels.md](labels.md)).

Keep the user's earlier decisions (kind, policies, models) unless the
answer would change them; ask rather than overwrite. That keep does not cover
a label the scheme no longer has. If nothing differs, say so and write nothing.

## 5. Write what was approved

- The profile goes into the file chosen in step 1, replacing an existing
  profile there. Moving a legacy section out of `AGENTS.md` deletes it there and
  leaves the rest of that file as it is.
- Set the profile's `Onboarded:` line to today and `git -C ~/.dotfiles rev-parse
  --short HEAD`, on a re-run too.
- Apply the approved label changes as [labels.md](labels.md) describes.
- Commit the profile where it was written: in the project like any change to
  it, or in the overlay submodule (always, on a work project).
- Project code and skill changes follow the project's process: commit them on a
  personal project; on a review-required one, put them on a branch for its
  merge-request flow and leave the merging to the user.

Report what was written where.

## Do not

- Guess a policy or a resource name; ask.
- Create, rename, or delete labels on a work project, or any label the user did
  not approve in the draft.
- Touch `~/.dotfiles/ai/`: project specifics belong to the project or its overlay.
- Write, stage, or commit anything in a work project's tree.
