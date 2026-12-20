#!/usr/bin/env bash
# Stop hook — flag the tmux window when the assistant finishes a turn.
# Registered for Grok by dotfiles.json, for Claude by dotcli.ai.claude and
# for Antigravity by dotcli.ai.antigravity.

# shellcheck source=notify_common.sh
. "${BASH_SOURCE[0]%/*}/notify_common.sh"

notify::collect_context

# Antigravity fires Stop with fullyIdle=false while background tasks/subagents
# are still running and will wake the turn back up.
# shellcheck disable=SC2154 # set by notify::collect_context
[[ $hook_fully_idle == false ]] && exit 0

# Grok also fires Stop at session end (reason channel_closed / shutdown).
# Antigravity's uppercase reasons all end a turn; an interrupt or an API
# error leaves the window unflagged, as under Claude.
# shellcheck disable=SC2154 # set by notify::collect_context
case $hook_reason in
    "" | end_turn | completed) ;;
    USER_CANCELED | ERROR) exit 0 ;;
    [[:upper:]]*) ;;
    *) exit 0 ;;
esac

notify::play_sound
notify::tmux_set_waiting
