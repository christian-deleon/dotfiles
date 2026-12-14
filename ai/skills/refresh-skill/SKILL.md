---
name: refresh-skill
description: Reload a skill the user just edited and redo the last answer given under it, as if the new version had been there all along. Use for /refresh-skill, 'I updated the skill, reload it', or 'redo that with the new version of the skill'.
argument-hint: "[skill-name]"
user-invocable: true
---

# Refresh skill

The user edited a skill while this session was using it, usually from another
window. The old version is still in this conversation, and the last answer was
written under it. The job is to read the current version and give that answer
again the way the new version asks for it, as though the old one never existed.

The most common failure is working from the old version that is still in
context: blending the two, or answering with a summary of what changed instead
of the redone answer.

## 1. Find the skill

Take the skill named in the argument. Without one, take the skill this
conversation used most recently. If that is unclear (several skills in play,
or none), ask which one.

## 2. Read the current version

Read the file itself with the Read tool; do not trust the copy already in
context, and do not rely on the harness having reloaded it:

| Where the skill lives | Path |
|---|---|
| Shared skills | `ai/skills/<name>/SKILL.md` in the dotfiles worktree it was edited in (ask which if unclear); `~/.dotfiles/ai/skills/<name>/SKILL.md` once it has landed |
| Machine-only skills | `~/.dotfiles/agent-files/env/*/skills/<name>/SKILL.md` |
| The project's own skills | the project's skills folder, such as `.claude/skills/<name>/` |

Also read any companion file the new version points to for the step you are
redoing. From here on, the new text wins wherever it differs from what is in
context.

## 3. Redo the last answer

Find the last answer you gave under that skill and the step of the skill it
belonged to. Redo that step as the new version describes it:

- Do what the new version asks for that the old one did not: reads, commands,
  checks.
- Reuse facts you already gathered only where they cannot have changed. Run
  checks on live state again (the tracker, other windows, branches, remote
  systems) rather than reusing their old results.
- Stop where the new version says to stop. Do not redo earlier steps the user
  already settled, and do not move past this one.

Reply with the redone answer only, in the form the new version gives: no
preamble, no "here is the updated version", no list of what changed.

## Already acted on

If the old answer led to changes (a labeled window, a commit, a filed issue),
leave them. When the new version would have done one of them differently, add
one line after the answer saying which, and ask before undoing it.
