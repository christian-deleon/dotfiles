#!/bin/bash
# Docker Sandboxes (sbx) handler — referenced from manifest.yaml.
# Sourced by scripts/lib.sh. Uses helpers: _info, _warn.

# wto sandboxes add their tier's allow list to every sandbox, so the global
# network policy must allow nothing (docs/sandbox.md). Switching presets wipes
# every global rule and stops running sandboxes, so this only says how.
install_sbx_config() {
    local allows
    command -v sbx >/dev/null 2>&1 || return 0
    allows="$(sbx policy ls 2>/dev/null | awk '$3 == "all" && match($0, /network: [0-9]+ allow/) {
        split(substr($0, RSTART, RLENGTH), w, " "); n += w[2] } END { print n + 0 }')"
    if [[ "$allows" -gt 0 ]]; then
        _warn "sbx's global network policy allows $allows host rules; wto sandboxes expect deny-all."
        _warn "  It ends running sandboxes and drops global rules: sbx --no-input policy reset --force && sbx policy init deny-all"
    fi
}
