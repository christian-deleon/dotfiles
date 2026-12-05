#!/bin/bash
# AI harness handlers — OpenCode. Referenced from manifest.yaml.
# Sourced by scripts/lib.sh; part of the ai*.sh handler set (see ai.sh).

# ~/.config/opencode is the stowed opencode package, so the links below land
# in its gitignored skills/ dir. Agents and rules go through
# generate-opencode-config.sh: OpenCode wants them as opencode.json keys.
install_ai_opencode() {
    local ai_dir="$DOTFILES_DIR/ai"
    local oc_dir="$HOME/.config/opencode"
    [[ -d "$ai_dir" ]] || { _warn "ai/ directory not found"; return 0; }
    ai_harness_enabled opencode || return 0

    # Never mkdir it: a real dir there makes the next stow back it up and
    # delete it, taking opencode.json with it.
    if [[ ! -d "$oc_dir" ]]; then
        _info "OpenCode config dir (~/.config/opencode) not stowed yet — skipping"
        return 0
    fi

    ensure_jq || return 0

    _info "Installing OpenCode config from ai/..."

    # Old layout: skills was a dir symlink into ~/.grok/skills. Remove the link
    # itself first — cleaning through it would delete Grok's skill links.
    if [[ -L "$oc_dir/skills" ]]; then
        rm -- "$oc_dir/skills"
    fi
    link_ai_entries "$ai_dir/skills" "$oc_dir/skills"

    if [[ -d "$oc_dir/commands" && ! -L "$oc_dir/commands" ]]; then
        clean_ai_symlinks "$oc_dir/commands"
    fi

    if [[ -x "$ai_dir/scripts/generate-opencode-config.sh" ]]; then
        local table="" out
        ai_models_resolve && table="$AI_MODELS_TABLE"
        if out="$("$ai_dir/scripts/generate-opencode-config.sh" "$ai_dir" "$oc_dir" "$table")"; then
            if [[ -n "$out" ]]; then
                note_change "updated ~/.config/opencode/opencode.json"
                _OPENCODE_RELOAD=1
            fi
        else
            _warn "Could not generate opencode.json"
        fi
    fi
    reload_opencode_service

    _success "Installed OpenCode config"
}

# The background `opencode serve --service` outlives config rewrites; without
# a reload every TUI keeps the old provider/model catalog. Reloads only when a
# writer set _OPENCODE_RELOAD since the last reload.
reload_opencode_service() {
    [[ "${_OPENCODE_RELOAD:-0}" == 1 ]] || return 0
    _OPENCODE_RELOAD=0
    command -v opencode >/dev/null 2>&1 || return 0
    opencode service status >/dev/null 2>&1 || return 0
    opencode reload >/dev/null 2>&1 || _warn "Could not reload OpenCode service; run: opencode service restart"
}

