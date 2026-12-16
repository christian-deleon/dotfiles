---
name: agent-audit
description: Audit how agents actually behave across all four harnesses against the intent in the dotfiles AGENTS.md. Subagents tag every instruction and correction the user typed since the last audit, skill loading is measured, and the report proposes changes. Use for /agent-audit.
argument-hint: "[since YYYY-MM-DD] (empty = since the last audit, or 30 days)"
disable-model-invocation: true
user-invocable: true
---

# Agent audit

The agent context in the dotfiles `ai/` folder declares how agents should
work, and the section "Agent context: what goes where" in the dotfiles
`AGENTS.md` declares how that context is organized. This skill compares that
intent with what happened day to day: what the user had to keep telling
agents, what they had to correct, and whether skills were loaded when they
should have been. The result is a report with evidence and proposed changes.
Nothing in `ai/` changes until the user approves.

`/agent-optimize` mines one conversation. This audits every session in every
harness since the last audit.

The most common failure is a report that sounds right: patterns asserted
from a few memorable prompts, or subagent claims passed on unchecked. Every
number comes from the tally, and every finding cites quotes you have read.
The second is proposing more text: the fix for a repeated correction is
usually rewording the rule that should have prevented it, not a new rule.

## Setup

- **Where:** create `${XDG_STATE_HOME:-$HOME/.local/state}/dotfiles/agent-audit/<today>/`
  (call it `$AUDIT`). It holds private text, so it never goes in a repo.
- **Since:** the date given with the command (`$ARGUMENTS`); otherwise the
  date of the newest earlier folder there; otherwise 30 days ago.
- **Script:** `ai/scripts/agent_context_usage.py` in the dotfiles checkout.
  Run it with `python3 -I`.

## Steps

1. **Export.** `prompts --out "$AUDIT" --since <since> --page-chars 60000`.
   It writes `prompts.jsonl` and `pages/page_NNN.txt`, sessions kept whole.
2. **Measure skill loading.** `skills --since <since> > "$AUDIT/skills.txt"`.
3. **Tag, in parallel.** Spawn one subagent per group of about four pages,
   all at once, on a cheaper model where the harness lets you choose (the
   `small` job in `ai/models.yaml`). Give each the brief in
   [tagging-brief.md](tagging-brief.md), with its page paths, the path of
   [codes.json](codes.json), and `"$AUDIT/tags/<first page>.json"` as output.
4. **Audit the files, in parallel with step 3.** Spawn one more subagent
   with this job: read the dotfiles `AGENTS.md` section "Agent context: what
   goes where", every file in `ai/rules/`, and every `SKILL.md` and
   `ai/agents/*.md`; report, each with `file:line` and a quote, (a) rules over
   the word budget, (b) general principles restated in skills or agents,
   (c) contradictions between files, (d) references to skills, rules or
   files that don't exist, (e) technology skills missing from the `tools`
   rule's "load the skill" line. Read-only.
5. **Check every harness has the same context.** List the rules and skills
   each enabled harness has installed (the live folders in `docs/ai.md`) and
   note any difference from `ai/`.
6. **Tally.** `tally "$AUDIT"`. Add `--split <date>` to compare before and
   after a change to the rules; `git log --format='%ad %s' --date=short --
   ai/rules ai/skills` gives the dates. Read the previous audit's
   `summary.json` to compare rates.
7. **Read the evidence yourself.** For each family that is large, growing,
   or corrected despite a rule, read at least ten of its quotes in
   `observations.json`, across sessions. Read the cited lines of every
   finding from step 4 before using it.
8. **Diagnose each gap** as one of:

   | What the record shows | Where the fix goes |
   |---|---|
   | Corrections in a family whose rule exists | That rule's wording: make the default a visible action |
   | Repeated instructions with no rule | A new line in the rule for that moment |
   | A skill rarely loaded when its files are edited | The `tools` rule's line, or the skill's description |
   | A skill asked for in plain words but not loaded | Make it loadable, or name it from a rule |
   | A contradiction or stale reference | The file that is wrong |
   | One harness behaves differently | Shared text first; harness wiring only if that fails |

   Look first for something to remove or reword. Stay within the rule word
   budget.

## Report

Save `$AUDIT/report.md`, then reply in the voice of the `talk-like-a-human`
rule:

1. **Verdict**: is day-to-day behavior aligned with the intent, in one or
   two sentences.
2. **Numbers**: prompts and sessions covered, the share of prompts with a
   correction and with a how-to-work instruction, and the change since the
   last audit.
3. **Gaps**, largest first: what the user keeps saying or correcting, with
   two or three short quotes, the count, the rule that should cover it, and
   why it isn't working.
4. **Proposed changes**: each with the file, the exact new or changed text,
   the evidence, and the number it should move.
5. **What was not checked**: a harness with no data, pages a subagent could
   not read, and anything else.

Then ask which proposals to apply. Apply only those, following the dotfiles
`AGENTS.md`. Quotes stay in `$AUDIT`, never in the repo or a commit message.
