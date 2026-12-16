# Category: tmux completions

# internal: complete ta/tk with tmux session names (bash-only; zsh via _tmux)
function _comp_tmux_attach() {
    _comp_reply "$(_comp_tmux_sessions)"
}
complete -F _comp_tmux_attach ta tk

# internal: complete wta, wtx and wtr with worktree branch and folder names
function _comp_wta() {
    _comp_reply "$(_comp_worktree_names)"
}
complete -F _comp_wta wta
complete -F _comp_wta wtx
complete -F _comp_wta wtr
