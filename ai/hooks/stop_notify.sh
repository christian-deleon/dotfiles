#!/usr/bin/env bash
# Stop hook — toast when the assistant finishes a turn.
# Registered for Grok by dotfiles.json, for Claude by ensure_claude_settings and
# for Antigravity by ensure_antigravity_hooks.

# shellcheck source=notify_common.sh
. "${BASH_SOURCE[0]%/*}/notify_common.sh"

notify::collect_context

# Antigravity fires Stop with fullyIdle=false while background tasks/subagents
# are still running and will wake the turn back up.
[[ $hook_fully_idle == false ]] && exit 0

# Grok also fires Stop at session end (reason channel_closed / shutdown).
# Antigravity's uppercase reasons all end a turn; an interrupt or an API
# error gets no toast, as under Claude.
case $hook_reason in
    "" | end_turn) ;;
    USER_CANCELED | ERROR) exit 0 ;;
    [[:upper:]]*) ;;
    *) exit 0 ;;
esac

notify-send -a "$tool" -i dialog-information -u low -t 3000 \
    "${tool} · ${project}${worktree:+ · $worktree}" "Turn complete"
notify::play_sound
notify::tmux_set_waiting
