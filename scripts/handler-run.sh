#!/bin/bash
# handler-run.sh <file> <function> [args...]: run one function from a handler
# script with the helpers in handler-lib.sh. dot runs every bash handler this
# way; each line appended to $DOT_CHANGES_FILE (note_change) is one change for
# its summary. bash 3.2-safe.

if [[ $# -lt 2 ]]; then
    echo "usage: handler-run.sh <file> <function> [args...]" >&2
    exit 64
fi

if [[ -z "${DOTFILES_DIR:-}" ]]; then
    DOTFILES_DIR="$(cd -P "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
fi
export DOTFILES_DIR

# shellcheck source=handler-lib.sh
. "$DOTFILES_DIR/scripts/handler-lib.sh"

file=$1 fn=$2
shift 2
case "$file" in
    /*) ;;
    *) file="$DOTFILES_DIR/$file" ;;
esac
# shellcheck disable=SC1090
. "$file" || exit 1
if ! declare -F "$fn" >/dev/null; then
    _error "Handler function not defined: $fn (in $file)"
    exit 127
fi
"$fn" "$@"
