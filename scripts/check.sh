#!/bin/bash
# Pre-commit checks: the CLI's lint, format, types and tests; dot self check
# (manifest, profiles, tombstones, models); bash -n on every script;
# descriptions; shellcheck on the remaining shell when it is installed.
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 1

fail=0
step() { printf '▸ %s\n' "$1"; }
bad() { fail=1; printf '  FAIL: %s\n' "$1"; }

# shellcheck source=bootstrap-uv.sh
. scripts/bootstrap-uv.sh
ensure_uv || exit 1

step "ruff"
uv run --project cli ruff check cli || bad "ruff check"
uv run --project cli ruff format --check cli || bad "ruff format"

step "pyright"
(cd cli && uv run pyright) || bad pyright

step "pytest"
(cd cli && uv run pytest -q) || bad pytest

step "dot self check"
DOTFILES_DIR=$PWD bin/dot self check || bad "dot self check"

step "bash -n"
for f in install.sh dot.sh bin/dot scripts/*.sh \
    scripts/handlers/*.sh scripts/tools/*.sh ai/hooks/*.sh \
    functions.d/*.sh completions.d/*.sh .functions \
    tmux/.config/tmux/wtc-popup.sh tmux/.config/tmux/project-popup.sh \
    tmux/.config/tmux/session-popup.sh; do
    bash -n "$f" || bad "$f"
done
sh -n tmux/.config/tmux/window-label.sh || bad window-label.sh

step "descriptions"
if ! out="$(bash scripts/check-descriptions.sh 2>&1)"; then
    grep -F FAIL <<<"$out" || printf '%s\n' "$out"
    bad "scripts/check-descriptions.sh"
fi

step "shellcheck"
if command -v shellcheck >/dev/null; then
    shellcheck -S warning install.sh dot.sh bin/dot scripts/*.sh scripts/handlers/*.sh \
        scripts/tools/*.sh ai/hooks/*.sh ||
        bad shellcheck
else
    echo "  skipped (shellcheck not installed)"
fi

if ((fail)); then
    echo "checks failed"
    exit 1
fi
echo "all checks passed"
