#!/usr/bin/env bash
# Record the agent session's state on its tmux pane for `dot wt ls` / `dot agent send`.
# Usage: session_state.sh <starting|working|idle|blocked|exited>
# Registered for Grok by dotfiles.json, for Claude by ensure_claude_settings and
# for Antigravity by ensure_antigravity_hooks.
# Must stay silent: Claude adds a hook's stdout to the model's context on some
# events. Always exits 0 so a tmux hiccup never blocks the agent.

state=${1:-}

# Only idle needs the payload. PostToolUse runs this on every tool call with
# the whole tool output, so drain the rest unread; exiting without reading
# can leave the harness writing into a closed pipe.
if [[ $state == idle ]]; then
    payload=$(exec cat 2>/dev/null)
else
    cat >/dev/null 2>&1
fi

[[ -n ${TMUX_PANE-} && -n $state ]] || exit 0

# Grok fires Stop again at session end (reason channel_closed / shutdown);
# SessionEnd records that as exited, so a late idle must not overwrite it.
# StopCancelled's reason (user_interrupt, ...) still ends the turn.
# A Grok subagent's turn end is not the session's. Antigravity fires Stop with
# fullyIdle=false while background tasks or subagents are still running.
if [[ $state == idle && ( $payload == *'"reason"'* || $payload == *'"subagentType"'* || $payload == *'"fullyIdle"'* ) ]]; then
    skip=$(exec jq -r '(.subagentType // "") != ""
        or ((.fullyIdle // true) == false)
        or ((.hook_event_name // "Stop") == "Stop" and (.reason // "end_turn") != "end_turn")' \
        <<<"$payload" 2>/dev/null)
    [[ $skip == true ]] && exit 0
fi

tmux set-option -p -t "$TMUX_PANE" @ai_state "$state" \; \
    set-option -p -t "$TMUX_PANE" @ai_state_at "${EPOCHSECONDS:-$(date +%s)}" >/dev/null 2>&1
exit 0
