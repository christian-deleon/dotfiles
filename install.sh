#!/bin/bash
#
# Dotfiles bootstrap: put uv and the dot CLI in place, then hand over to
# `dot self install`, which sets up core config and installs a profile.
#
# Usage:
#   ./install.sh                  Interactive install (profile or manual)
#   ./install.sh --profile <name> Install a profile without prompts
#   ./install.sh --help           Show dot self install's usage
#
# Runs under macOS's bash 3.2 with only git, curl and tar installed.

set -e

DOTFILES_DIR="${DOTFILES_DIR:-$HOME/.dotfiles}"

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
root=$(cd "$DOTFILES_DIR" 2>/dev/null && pwd -P) || root=$DOTFILES_DIR
if [ "$here" != "$root" ]; then
    echo "install.sh: $here is not the live dotfiles checkout ($DOTFILES_DIR)." >&2
    echo "Run it from $DOTFILES_DIR, or test this copy with DOTFILES_DIR=$here and a scratch HOME." >&2
    exit 1
fi

for tool in git curl tar; do
    if ! command -v "$tool" >/dev/null 2>&1; then
        echo "install.sh: $tool is required; install it and rerun" >&2
        exit 1
    fi
done

# shellcheck source=scripts/bootstrap-uv.sh
. "$DOTFILES_DIR/scripts/bootstrap-uv.sh"
ensure_uv

bin_dir=${DOTFILES_BIN_DIR:-$HOME/.local/bin}
mkdir -p "$bin_dir"
ln -sfn "$DOTFILES_DIR/bin/dot" "$bin_dir/dot"

exec "$DOTFILES_DIR/bin/dot" self install "$@"
