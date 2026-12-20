#!/usr/bin/env bash
# SessionStart hook: tell the agent how its folder is laid out (bare project or
# plain clone, main checkout or linked worktree, tmux or not), so it never has
# to guess. Prints `dot project where` as additionalContext; prints nothing
# outside a git repository or when dot is missing. Always exits 0.
# Registered for Grok by dotfiles.json and for Claude by dotcli.ai.claude.

payload=$(exec cat 2>/dev/null)
cwd=$(jq -r '.cwd // empty' <<<"$payload" 2>/dev/null)
[[ -d $cwd ]] || cwd=$PWD

dot=$(command -v dot 2>/dev/null)
[[ -n $dot ]] || dot=$HOME/.dotfiles/bin/dot
[[ -x $dot ]] || exit 0

where=$(cd "$cwd" 2>/dev/null && "$dot" project where 2>/dev/null) || exit 0
[[ -n $where ]] || exit 0

jq -n --arg c "Session layout, from git and \$TMUX at session start: $where" \
    '{hookSpecificOutput: {hookEventName: "SessionStart", additionalContext: $c}}' 2>/dev/null
exit 0
