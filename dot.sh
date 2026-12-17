#!/bin/bash
# dot.sh: the old entry point, kept so machines cut over on their next
# `dot update`. The old code pulls, then execs this file with `update`
# (DOT_UPDATE_PULLED=1, its phases and changes in DOT_PHASES / DOT_CHANGES);
# that run finishes in `bin/dot self update`. Other commands map to their new
# names. Runs under macOS's bash 3.2.

set -e

DOTFILES_DIR="${DOTFILES_DIR:-$HOME/.dotfiles}"
export DOTFILES_DIR
dot="$DOTFILES_DIR/bin/dot"

# A JSON string holding $1.
_json_string() {
    local s=$1
    s=${s//\\/\\\\}
    s=${s//\"/\\\"}
    s=${s//$'\t'/\\t}
    printf '"%s"' "$s"
}

# The run-state file `dot self update --resumed` reads, from the old code's
# DOT_PHASES ("name=secs ...") and DOT_CHANGES (one per line).
_resume_state() {
    local file=$1 entry sep="" line
    {
        printf '{"phases": ['
        for entry in ${DOT_PHASES:-}; do
            printf '%s[%s, %s]' "$sep" "$(_json_string "${entry%%=*}")" "${entry#*=}"
            sep=", "
        done
        printf '], "changes": ['
        sep=""
        while IFS= read -r line; do
            [ -n "$line" ] || continue
            printf '%s%s' "$sep" "$(_json_string "$line")"
            sep=", "
        done <<<"${DOT_CHANGES:-}"
        printf ']}\n'
    } >"$file"
}

case "${1:-}" in
    update)
        if [ -n "${DOT_UPDATE_PULLED:-}" ]; then
            state_dir="${XDG_STATE_HOME:-$HOME/.local/state}/dotfiles"
            mkdir -p "$state_dir"
            state=$(mktemp "$state_dir/update-XXXXXX")
            _resume_state "$state"
            unset DOT_UPDATE_PULLED DOT_PHASES DOT_CHANGES
            exec "$dot" self update --resumed "$state"
        fi
        shift
        exec "$dot" self update "$@"
        ;;
    help)
        shift
        exec "$dot" self aliases "$@"
        ;;
    ai-tool)
        shift
        exec "$dot" ai tool "$@"
        ;;
    mcp-regen)
        exec "$dot" ai mcp
        ;;
    agent)
        shift
        sub=${1:-}
        [ $# -gt 0 ] && shift
        case $sub in
            env) exec "$dot" ai env "$@" ;;
            unlink | rm) exec "$dot" project unlink ;;
            list | ls) exec "$dot" project list ;;
            status | st) exec "$dot" project status ;;
            update | up | pull) exec "$dot" project pull ;;
            "" | help | -h | --help) exec "$dot" project ;;
            *) exec "$dot" project "$sub" "$@" ;;
        esac
        ;;
    install | profile | edit)
        exec "$dot" self "$@"
        ;;
    *)
        exec "$dot" "$@"
        ;;
esac
