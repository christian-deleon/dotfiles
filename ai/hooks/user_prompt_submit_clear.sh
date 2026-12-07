#!/usr/bin/env bash
# UserPromptSubmit hook — clear the tmux @ai_waiting flag set by Stop/Notification.
# Registered for Grok by dotfiles.json, for Claude by ensure_claude_settings and
# for Antigravity by ensure_antigravity_hooks.

# shellcheck source=notify_common.sh
. "${BASH_SOURCE[0]%/*}/notify_common.sh"

# Drain stdin so a large PreInvocation payload does not hit a closed pipe.
cat >/dev/null 2>&1
notify::tmux_clear_waiting
