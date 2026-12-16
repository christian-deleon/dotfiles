#!/usr/bin/env bash
# Notification hook — flag the tmux window when the assistant is waiting on the user.
# Registered for Grok by dotfiles.json, for Claude by dotcli.ai.claude and
# for Antigravity by dotcli.ai.antigravity.

# shellcheck source=notify_common.sh
. "${BASH_SOURCE[0]%/*}/notify_common.sh"

notify::tmux_set_waiting
