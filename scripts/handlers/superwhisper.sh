#!/bin/bash
# Superwhisper handler — referenced from manifest.yaml.
# Run by scripts/handler-run.sh. Uses helpers from scripts/handler-lib.sh: _info, _success, _warn.
#
# ~/.config/superwhisper also holds the license and cloud credentials, and the
# CLI validates and applies settings live, so the tracked file is applied
# through the CLI instead of being stowed. Vocabulary is additive: terms the
# app learned on its own are kept.

install_superwhisper_config() {
    local src="$DOTFILES_DIR/superwhisper/config.json"

    if ! command -v superwhisper >/dev/null 2>&1; then
        _info "Superwhisper not installed (omarchy install dictation superwhisper); skipping its settings"
        return 0
    fi
    if [[ ! -f "$src" ]]; then
        _warn "superwhisper config not found: $src"
        return 1
    fi

    local section key value
    for section in general audio; do
        while IFS=$'\t' read -r key value; do
            superwhisper "$section" set "$key" "$value" >/dev/null ||
                _warn "superwhisper $section set $key failed"
        done < <(jq -r --arg s "$section" '.[$s] // {} | to_entries[] | [.key, (.value | tojson)] | @tsv' "$src")
    done

    # Every `shortcuts set` reloads Hyprland, even with an unchanged value, and a
    # reload re-runs the monitor layout. Set only the shortcuts that differ;
    # `show` reports an unbound shortcut as "" where the tracked file says "none".
    while IFS=$'\t' read -r key value; do
        superwhisper shortcuts set "$key" "${value:-none}" >/dev/null ||
            _warn "superwhisper shortcuts set $key failed"
    done < <(superwhisper shortcuts show | jq -r --slurpfile want "$src" '
        .shortcuts as $have
        | $want[0].shortcuts // {} | to_entries[]
        | select((if .value == "none" then "" else .value end) != ($have[.key] // ""))
        | [.key, .value] | @tsv')

    local have term
    have=$(superwhisper vocab show | jq -r '.config.terms[]')
    while IFS= read -r term; do
        grep -qxF -- "$term" <<<"$have" && continue
        superwhisper vocab add "$term" >/dev/null || _warn "superwhisper vocab add $term failed"
    done < <(jq -r '.vocabulary // [] | .[]' "$src")

    _success "Applied Superwhisper settings"
}
