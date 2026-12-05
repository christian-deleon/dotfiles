#!/bin/bash
# Pre-commit checks: bash -n on every script, descriptions, YAML parses,
# and shellcheck on the installer core when shellcheck is installed.
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 1

fail=0
step() { printf '▸ %s\n' "$1"; }
bad() { fail=1; printf '  FAIL: %s\n' "$1"; }

step "bash -n"
for f in install.sh dot.sh scripts/*.sh scripts/lib/*.sh scripts/dot/*.sh \
    scripts/handlers/*.sh scripts/tools/*.sh bin/wto ai/hooks/*.sh \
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

step "yaml"
for f in manifest.yaml tombstones.yaml ai/models.yaml profiles/*.yaml; do
    yq '.' "$f" >/dev/null || bad "$f"
done

step "shellcheck"
if command -v shellcheck >/dev/null; then
    shellcheck -S warning install.sh dot.sh scripts/lib/*.sh || bad shellcheck
else
    echo "  skipped (shellcheck not installed)"
fi

if ((fail)); then
    echo "checks failed"
    exit 1
fi
echo "all checks passed"
