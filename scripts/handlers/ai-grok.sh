#!/bin/bash
# AI harness handlers — Grok. Referenced from manifest.yaml.
# Sourced by scripts/lib.sh; part of the ai*.sh handler set (see ai.sh).

# grok's bash completion is ~360 KB; sourcing it costs every new shell. Cache it
# where bash-completion loads it on the first <Tab> for grok instead.
ensure_grok_completion() {
    command -v grok &>/dev/null || return 0
    local dest="${XDG_DATA_HOME:-$HOME/.local/share}/bash-completion/completions/grok"
    local tmp
    mkdir -p "${dest%/*}" || return 0
    tmp="$(mktemp "${dest%/*}/.grok.XXXXXX")" || return 0
    if ! grok completions bash >"$tmp" 2>/dev/null || [[ ! -s "$tmp" ]]; then
        rm -f -- "$tmp"
        _warn "Could not generate grok bash completion"
        return 0
    fi
    if cmp -s "$tmp" "$dest"; then
        rm -f -- "$tmp"
        return 0
    fi
    if chmod 644 "$tmp" && mv -f -- "$tmp" "$dest"; then
        note_change "updated grok bash completion"
    else
        rm -f -- "$tmp"
    fi
}

# Merge baseline grants from grok/.grok/trusted_folders.toml into the live
# store at ~/.grok/trusted_folders.toml. Never symlink/replace that file —
# Grok mutates it at runtime for per-path decisions. $HOME and ~ in managed
# path keys are expanded so the same source works across machines.
ensure_grok_trusted_folders() {
    local managed="$DOTFILES_DIR/grok/.grok/trusted_folders.toml"
    local dest="$HOME/.grok/trusted_folders.toml"
    [[ -f "$managed" ]] || return 0

    [[ -d "$HOME/.grok" ]] || mkdir -p "$HOME/.grok"
    if [[ ! -f "$dest" ]]; then
        : >"$dest"
        chmod 600 "$dest" || true
    fi

    local line path header
    local -a paths=()
    while IFS= read -r line || [[ -n $line ]]; do
        [[ $line =~ ^\[folders\.\"([^\"]+)\"\]$ ]] || continue
        path=${BASH_REMATCH[1]}
        path=${path//\$HOME/$HOME}
        path=${path/#\~/$HOME}
        paths+=("$path")
    done <"$managed"

    local added=0 content=""
    IFS= read -r -d '' content < "$dest" || true
    for path in ${paths[@]+"${paths[@]}"}; do
        header="[folders.\"${path}\"]"
        [[ "$content" == *"$header"* ]] && continue
        if [[ -s $dest ]]; then
            # Separate tables with a blank line; ensure trailing newline first.
            [[ -n $(tail -c1 "$dest" 2>/dev/null || true) ]] && printf '\n' >>"$dest"
            printf '\n' >>"$dest"
        fi
        {
            printf '%s\n' "$header"
            printf 'trusted = true\n'
            printf 'decided_at = %s\n' "$(date +%s)"
        } >>"$dest"
        content+="$header"
        added=$((added + 1))
        _info "Trusted Grok folder: $path"
    done

    chmod 600 "$dest" 2>/dev/null || true
    if ((added > 0)); then
        note_change "trusted $added Grok folders"
        _success "Merged $added Grok folder trust grant(s) into trusted_folders.toml"
    else
        _success "Grok folder trust grants already present"
    fi
}

# Grok-only settings overlay at grok/.grok/overlays/<profile>.toml, if any.
grok_profile_overlay() {
    local profile overlay
    profile="$(read_active_profile)"
    overlay="$DOTFILES_DIR/grok/.grok/overlays/${profile}.toml"
    [[ -n "$profile" && -f "$overlay" ]] || return 1
    printf '%s\n' "$overlay"
}

# Seed live config.toml if missing; never symlink it (Grok mutates the file).
# Always force [compat.claude] off (the Claude adapter fills ~/.claude, so
# scanning it would load everything twice) and [folder_trust] enabled = false.
# Always upsert grok/.grok/base.toml, then the profile overlay (profile wins).
ensure_grok_config() {
    local seed="$DOTFILES_DIR/grok/.grok/config.toml"
    local dest="$HOME/.grok/config.toml"
    local merger="$DOTFILES_DIR/ai/scripts/merge-grok-mcp.py"
    local base="$DOTFILES_DIR/grok/.grok/base.toml"
    local overlay="" out
    local -a args=()

    [[ -d "$HOME/.grok" ]] || mkdir -p "$HOME/.grok"
    if [[ ! -f "$dest" && -f "$seed" ]]; then
        cp "$seed" "$dest"
        chmod 600 "$dest"
        _info "Seeded ~/.grok/config.toml from repo"
        note_change "seeded ~/.grok/config.toml"
    fi

    if [[ ! -f "$merger" ]]; then
        return
    fi

    [[ -f "$base" ]] && args+=(--overlay "$base")
    overlay=$(grok_profile_overlay) || overlay=""
    [[ -n "$overlay" ]] && args+=(--overlay "$overlay")
    if out="$(python3 "$merger" "$dest" ${args[@]+"${args[@]}"})"; then
        [[ -z "$out" ]] || note_change "updated ~/.grok/config.toml"
    else
        _warn "Could not merge the Grok base config and profile overlay"
    fi
}

install_ai_grok() {
    local ai_dir="$DOTFILES_DIR/ai"
    [[ -d "$ai_dir" ]] || { _warn "ai/ directory not found"; return 0; }
    ai_harness_enabled grok || return 0

    _info "Installing Grok Build config from ai/..."

    link_ai_entries "$ai_dir/skills" "$HOME/.grok/skills"
    install_ai_agents grok "$HOME/.grok/agents"
    link_ai_entries "$ai_dir/hooks" "$HOME/.grok/hooks"
    link_ai_rules_flat "$ai_dir/rules" "$HOME/.grok/rules"

    local grok_cfg_src="$DOTFILES_DIR/grok/.grok"
    if [[ -f "$grok_cfg_src/pager.toml" ]]; then
        link_file "$grok_cfg_src/pager.toml" "$HOME/.grok/pager.toml"
    fi

    ensure_grok_config
    ensure_grok_trusted_folders
    ensure_grok_completion

    _success "Installed Grok Build config"
}

