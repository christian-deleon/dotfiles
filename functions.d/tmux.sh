# Category: Tmux

# Open tmux 3-pane layout with an AI tool and LazyVim
function tav() {
    # Usage: tav [-t <ai_cmd>] [-f <prompt file>] [prompt...]. See `dot wt layout --help`.
    command dot wt layout "$@"
}

# Open tmux 4-pane layout with an AI tool, LazyVim, and k9s
function tavk() {
    command dot wt layout --k9s "$@"
}

# Start an agent session in a new worktree window
function wtc() {
    # Usage: wtc [-p <prompt>] [-n|--no-switch] [-j <job>] [-m <model>] [-e <effort>] [branch [base]]
    # Jumps to the new window unless -n. The work happens in `dot wt new`.
    local switch=--switch
    local -a args=()
    while (($#)); do
        case $1 in
            -n|--no-switch) switch="" ;;
            -p|--prompt|-f|--prompt-file|-j|--job|-m|--model|-e|--effort) args+=("$1" "${2-}"); shift ;;
            *) args+=("$1") ;;
        esac
        (($#)) && shift
    done
    command dot wt new ${switch:+"$switch"} "${args[@]}"
}

# Go back to a session by branch or folder (fzf if none)
function wta() {
    # Usage: wta [-p <prompt>] [branch|folder]. The work happens in `dot wt open`.
    command dot wt open --switch "$@"
}

# Open a window for every session in the project
function wtaa() {
    command dot wt open --all --switch "$@"
}

# Close the session you are in, or pick sessions to close
function wtx() {
    # Usage: wtx [-y] [--merged|--park|--discard] [branch|folder...].
    # In a session folder with no names, closes it.
    local arg
    for arg in "$@"; do
        [[ $arg == -* ]] || { command dot wt close "$@"; return; }
    done
    if [[ -n ${TMUX-} ]] && git rev-parse --show-toplevel &>/dev/null; then
        command dot wt close --here "$@"
    else
        command dot wt close "$@"
    fi
}

# Tmux session picker (switch/kill/rename via keybinds)
function ts() {
    if ! command -v tmux &>/dev/null; then
        echo "Error: tmux is not installed"
        return 1
    fi

    if ! command -v fzf &>/dev/null; then
        echo "Error: fzf is not installed"
        return 1
    fi

    if ! tmux list-sessions &>/dev/null; then
        echo "No tmux sessions found"
        return 1
    fi

    local out key
    out=$(tmux list-sessions -F "#{session_name}: #{session_windows} windows (created #{t:session_created})" \
        | fzf --multi \
            --prompt="tmux session: " \
            --height=60% \
            --reverse \
            --header=$'ENTER: switch  |  Ctrl-X: kill (TAB to multi)\nCtrl-R: rename' \
            --expect=ctrl-x,ctrl-r \
            --preview='tmux capture-pane -ep -t {1}' \
            --preview-window=right:60%:wrap)
    [[ -z "$out" ]] && return 0

    # `--expect` puts the pressed key on line 1 (empty for ENTER); selections follow.
    key=$(head -n1 <<< "$out")
    local -a picks=()
    local line name
    while IFS= read -r line; do
        name="${line%%:*}"
        [[ -n "$name" ]] && picks+=("$name")
    done < <(tail -n +2 <<< "$out")

    (( ${#picks[@]} )) || return 0

    case "$key" in
        ctrl-x)
            local current=""
            [[ -n "$TMUX" ]] && current=$(tmux display-message -p '#S')

            local kill_current=0 t
            for t in "${picks[@]}"; do
                if [[ "$t" == "$current" ]]; then
                    kill_current=1
                    continue
                fi
                tmux kill-session -t "$t" && echo "killed: $t"
            done

            (( kill_current )) || return 0

            # Switch the attached client to any surviving session before killing
            # current, so the user isn't detached.
            local survivor
            survivor=$(tmux list-sessions -F '#{session_name}' 2>/dev/null \
                | grep -vxF "$current" | head -n1)
            if [[ -z "$survivor" ]]; then
                echo "warning: '$current' is the only remaining session; skipping to avoid detach" >&2
                return 1
            fi
            tmux switch-client -t "$survivor"
            tmux kill-session -t "$current" && echo "killed: $current (switched to $survivor)"
            ;;
        ctrl-r)
            local target="${picks[0]}" new
            read -r -p "rename '$target' → " new
            [[ -z "$new" ]] && { echo "cancelled"; return 0; }
            tmux rename-session -t "$target" "$new" && echo "renamed: $target → $new"
            ;;
        "")
            local target="${picks[0]}"
            if [[ -n "$TMUX" ]]; then
                tmux switch-client -t "$target"
            else
                tmux attach -t "$target"
            fi
            ;;
    esac
}

# Pick a project and open or attach to its tmux session
function tp() {
    local cmd
    for cmd in tmux fzf; do
        if ! command -v "$cmd" &>/dev/null; then
            echo "Error: $cmd is not installed"
            return 1
        fi
    done
    "$HOME/.config/tmux/project-popup.sh"
}

# Switch tmux window across all sessions with fzf
function tw() {
    if ! command -v tmux &>/dev/null; then
        echo "Error: tmux is not installed"
        return 1
    fi

    if ! command -v fzf &>/dev/null; then
        echo "Error: fzf is not installed"
        return 1
    fi

    if ! tmux list-sessions &>/dev/null; then
        echo "No tmux sessions found"
        return 1
    fi

    local target
    target=$(tmux list-windows -a -F '#{session_name}:#{window_index} #{window_name}#{?window_active, *,}' \
        | fzf \
            --prompt="tmux window: " \
            --height=60% \
            --reverse \
            --preview='tmux capture-pane -ep -t {1}' \
            --preview-window=right:60%:wrap \
        | awk '{print $1}')
    [[ -z "$target" ]] && return 0

    if [[ -n "$TMUX" ]]; then
        tmux switch-client -t "$target"
    else
        tmux attach -t "$target"
    fi
}
