#!/usr/bin/env bash
# Popups get no TMUX_PANE, and dot wt picks the session for the new window from it.
set -u
TMUX_PANE=$(tmux display-message -p '#{pane_id}') && export TMUX_PANE
# Escape cancels; the short timeout keeps arrow keys (also \e-prefixed) working.
set -o emacs
bind 'set keyseq-timeout 50'
bind -x '"\e": exit 0'
read -r -e -p 'Branch (blank for a codename): ' -a args || exit 0
dot wt new --switch ${args[@]+"${args[@]}"} && exit 0
printf '\nPress Enter to close '
read -r _
