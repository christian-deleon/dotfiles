# Category: General

# Run dot; reload shell definitions after dot self update
function dot() {
    # Only the definition files: re-sourcing .commonrc in a live shell would
    # stack another `history -a` onto PROMPT_COMMAND.
    local rc=0 _f
    command dot "$@" || rc=$?
    if [[ ${1-} == update || ${1-} == self && ${2-} == update ]]; then
        [[ -f $HOME/.aliases ]] && source "$HOME/.aliases"
        [[ -f $HOME/.functions ]] && source "$HOME/.functions"
        for _f in "$HOME/.dotfiles/completions.d"/*.sh; do
            [[ -r $_f ]] && source "$_f"
        done
    fi
    return "$rc"
}

# Create a new directory and enter it
function mkd() {
    mkdir -p "$@" && cd "$@"
}

# Change to the root directory of the current git repository
function cdr() {
    local root
    root="$(git rev-parse --show-toplevel)" || return 1

    cd "$root" || return 1

    if [ $# -gt 0 ]; then
        cd "$@"
    fi
}

# Run cloc respecting .gitignore (defaults to current dir)
function clocg() {
    local args=("${@:-.}")
    if [[ -f .gitignore ]]; then
        cloc --fmt=1 --thousands-delimiter=, --vcs=git "${args[@]}"
    else
        cloc --fmt=1 --thousands-delimiter=, "${args[@]}"
    fi
}

# Kill processes with fzf (Ctrl-K for SIGKILL)
function pk() {
    if ! command -v fzf &>/dev/null; then
        echo "Error: fzf is not installed"
        return 1
    fi

    local out key
    out=$(ps -eo pid,user,%cpu,%mem,command \
        | fzf --multi \
            --header-lines=1 \
            --prompt="kill: " \
            --height=60% \
            --reverse \
            --header=$'ENTER: SIGTERM  |  Ctrl-K: SIGKILL\nTAB to multi-select' \
            --expect=ctrl-k)
    [[ -z "$out" ]] && return 0

    key=$(head -n1 <<< "$out")
    local -a pids=()
    local line pid
    while IFS= read -r line; do
        pid=$(awk '{print $1}' <<< "$line")
        [[ -n "$pid" ]] && pids+=("$pid")
    done < <(tail -n +2 <<< "$out")

    (( ${#pids[@]} )) || return 0

    local sig="TERM"
    [[ "$key" == "ctrl-k" ]] && sig="KILL"

    local p
    for p in "${pids[@]}"; do
        if kill "-$sig" "$p" 2>/dev/null; then
            echo "killed ($sig): $p"
        else
            echo "failed: $p" >&2
        fi
    done
}

# Delete shell history entries with fzf (TAB multi-select)
function hdf() {
    if ! command -v fzf &>/dev/null; then
        echo "Error: fzf is not installed"
        return 1
    fi
    if [[ -z "$BASH_VERSION" ]]; then
        echo "hdf: only supported on bash (needs 'history -d')" >&2
        return 1
    fi

    local out
    out=$(history \
        | fzf --multi \
            --tac \
            --prompt="forget: " \
            --height=60% \
            --reverse \
            --header=$'ENTER: delete selected from history\nTAB to multi-select' \
            --tiebreak=index)
    [[ -z "$out" ]] && return 0

    # Collect offsets (first column of each selected line)
    local -a offsets=()
    local line off
    while IFS= read -r line; do
        off=$(awk '{print $1}' <<< "$line")
        [[ "$off" =~ ^[0-9]+$ ]] && offsets+=("$off")
    done <<< "$out"

    (( ${#offsets[@]} )) || return 0

    # Delete high-to-low so earlier deletions don't renumber later offsets.
    local o
    for o in $(printf '%s\n' "${offsets[@]}" | sort -rn); do
        history -d "$o" && echo "forgot [$o]"
    done
    history -w
}

# De-dupe saved history, keeping the most recent of each
function histdedup() {
    if [[ -z "$BASH_VERSION" ]]; then
        echo "histdedup: bash only" >&2
        return 1
    fi
    if [[ "$(type -t lumos)" != builtin ]]; then
        local so=""
        [[ -f "$HOME/.local/lib/lumos/lumos.so" ]] && so="$HOME/.local/lib/lumos/lumos.so"
        if [[ -f "$HOME/.local/bin/lumos.so" ]] && { [[ -z "$so" ]] || [[ "$HOME/.local/bin/lumos.so" -nt "$so" ]]; }; then
            so="$HOME/.local/bin/lumos.so"
        fi
        if [[ -z "$so" ]] || ! enable -f "$so" lumos 2>/dev/null; then
            echo "histdedup: lumos plugin not installed (run: dot self install lumos)" >&2
            return 1
        fi
    fi

    local hf="${HISTFILE:-$HOME/.bash_history}"
    local file_before file_after mem_before mem_after mem
    file_before=$(wc -l <"$hf" 2>/dev/null || echo 0)

    lumos dedup-history "$hf"
    file_after=$(wc -l <"$hf" 2>/dev/null || echo 0)

    mem="$(mktemp)" || return 1
    history -w "$mem"
    mem_before=$(wc -l <"$mem" 2>/dev/null || echo 0)
    lumos dedup-history "$mem"
    mem_after=$(wc -l <"$mem" 2>/dev/null || echo 0)
    history -c
    history -r "$mem"
    rm -f "$mem" "${mem}.mtime"
    echo "history de-duplicated (file ${file_before// /}→${file_after// /} lines, session ${mem_before// /}→${mem_after// /})"
}

# Full OS package update (omarchy/brew/yay|pacman/apt/dnf)
function pkgup() {
    if [[ "$OSTYPE" == darwin* ]]; then
        if ! command -v brew &>/dev/null; then
            echo "pkgup: brew not found" >&2
            return 1
        fi
        # Do not chain with && after `brew update`: a single unreachable/broken
        # tap makes update exit non-zero even when core taps refreshed, which
        # previously skipped upgrade + cleanup entirely.
        if ! brew update; then
            echo "pkgup: brew update reported errors (broken/unreachable tap?); continuing with upgrade" >&2
        fi
        brew upgrade || return $?
        brew cleanup || return $?
        # doctor often exits non-zero for warnings — informative only
        brew doctor || true
    elif [[ -d /usr/share/omarchy || -d "$HOME/.local/share/omarchy" ]]; then
        # Omarchy's pacman hook aborts a raw -Syu; omarchy update sets the
        # allowlisted env and also runs snapshot/keyring/migrations/hooks.
        if ! command -v omarchy &>/dev/null; then
            echo "pkgup: omarchy command not found" >&2
            return 1
        fi
        omarchy update "$@"
    elif command -v pacman &>/dev/null; then
        if command -v yay &>/dev/null; then
            yay -Syu --noconfirm && yay -Yc --noconfirm
        else
            sudo pacman -Syu --noconfirm
        fi
    elif command -v apt-get &>/dev/null; then
        sudo apt-get update \
            && sudo apt-get upgrade -y \
            && sudo apt-get autoremove -y \
            && sudo apt-get autoclean
    elif command -v dnf &>/dev/null; then
        sudo dnf upgrade -y && sudo dnf autoremove -y
    else
        echo "pkgup: no supported package manager (brew/yay|pacman/apt/dnf)" >&2
        return 1
    fi
}
