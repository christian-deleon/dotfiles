#!/bin/bash
# AI harness handlers — Antigravity CLI (agy). Referenced from manifest.yaml.
# Sourced by scripts/lib.sh; part of the ai*.sh handler set (see ai.sh).
#
# Antigravity reads ~/.gemini/config/, which the Antigravity App and IDE share.
# Omarchy links its own skills into skills/ there; those links point outside
# ai/, so the link sync leaves them alone.

AI_RULE_RENDERED_MARK='# Rendered by the dotfiles installer from ai/rules/'

# Antigravity loads a file in rules/ only when its frontmatter names a
# trigger, and ai/rules/ files have none. Each stub declares `trigger: always_on`
# and inlines the canonical file via `@[label](path)` so edits to ai/rules/
# take effect live without `dot update`. Basenames are flattened like the
# other harnesses'; a stub is rewritten only when it changes.
render_antigravity_rules() {
    local src="$1" dest="$2" f name stem inc want cur line3 rendered=0 keep="" nl=$'\n'
    [[ -d "$src" ]] || return 0
    [[ -d "$dest" ]] || mkdir -p "$dest"

    while IFS= read -r -d '' f; do
        name="${f##*/}"
        case "$nl$keep" in *"$nl$name$nl"*) _warn "Rule name collision, skipping: $f"; continue ;; esac
        keep+="$name$nl"
        stem="${name%.md}"
        inc="$f"
        # shellcheck disable=SC2088 # literal ~/: Antigravity expands ~/ in @[label](path)
        [[ "$inc" == "$HOME/"* ]] && inc="~/${inc#"$HOME"/}"
        want="---${nl}trigger: always_on${nl}$AI_RULE_RENDERED_MARK${f#"$src"/}; edit that file directly.${nl}---${nl}@[$stem]($inc)${nl}"
        if [[ -e "$dest/$name" ]]; then
            line3=""
            { IFS= read -r _ && IFS= read -r _ && IFS= read -r line3; } < "$dest/$name" || true
            if [[ -L "$dest/$name" || "$line3" != "$AI_RULE_RENDERED_MARK"* ]]; then
                _warn "Path already exists, skipping: $dest/$name"
                continue
            fi
            cur=""
            IFS= read -r -d '' cur < "$dest/$name" || true
            [[ "$cur" == "$want" ]] && continue
        fi
        if printf '%s' "$want" > "$dest/.$name.$$" && mv -f -- "$dest/.$name.$$" "$dest/$name"; then
            rendered=$((rendered + 1))
        else
            rm -f -- "$dest/.$name.$$"
            _warn "Could not render $dest/$name"
        fi
    done < <(find "$src" -name '*.md' -type f -print0 | sort -z)

    for f in "$dest"/*.md; do
        [[ -f "$f" && ! -L "$f" ]] || continue
        case "$nl$keep" in *"$nl${f##*/}$nl"*) continue ;; esac
        line3=""
        { IFS= read -r _ && IFS= read -r _ && IFS= read -r line3; } < "$f" || true
        if [[ "$line3" == "$AI_RULE_RENDERED_MARK"* ]]; then
            rm -f -- "$f"
            note_change "removed ~/${f#"$HOME"/}"
        fi
    done
    ((rendered == 0)) || note_change "rendered $rendered rules in ~/${dest#"$HOME"/}"
}

# Own the "dotfiles" entry of ~/.gemini/config/hooks.json; other entries
# (yours, or toggled in /hooks) are kept. Antigravity has no prompt-submit,
# notification or session-end events: PreInvocation stands in for prompt
# submit, a PreToolUse on ask_question marks the session blocked, and wto
# marks the pane exited when agy quits. PreToolUse handlers must print a
# decision, so that one ends by allowing the call.
ensure_antigravity_hooks() {
    local dest="$HOME/.gemini/config/hooks.json"
    local d="$DOTFILES_DIR/ai/hooks" tmp
    local allow="echo '{\"decision\":\"allow\"}'"

    ensure_jq || return 0
    mkdir -p "${dest%/*}"
    tmp="$(mktemp "$dest.XXXXXX")"
    if ! { if [[ -s "$dest" ]]; then cat -- "$dest"; else printf '{}'; fi; } | jq --arg d "$d" --arg allow "$allow" '
        if type != "object" then error("not an object") else . end
        | . as $orig
        | def cmd($c; $t): {type: "command", command: ($d + "/" + $c), timeout: $t};
        .dotfiles = {
          SessionStart: [cmd("session_state.sh idle"; 5)],
          PreInvocation: [cmd("user_prompt_submit_clear.sh"; 5), cmd("session_state.sh working"; 5)],
          PreToolUse: [{matcher: "^ask_question$", hooks: [
            cmd("notification_notify.sh; " + $d + "/session_state.sh blocked; " + $allow; 10)
          ]}],
          PostToolUse: [{matcher: "", hooks: [cmd("session_state.sh working"; 5)]}],
          Stop: [cmd("stop_notify.sh"; 10), cmd("session_state.sh idle"; 5), cmd("issue_close_gate.sh"; 30)]
        }
        | if . == $orig then empty else . end
        ' > "$tmp" 2>/dev/null; then
        _warn "Could not parse or merge ~/.gemini/config/hooks.json — leaving Antigravity hooks unchanged"
        rm -f -- "$tmp"
        return 0
    fi
    if [[ ! -s "$tmp" ]]; then
        rm -f -- "$tmp"
        return 0
    fi
    chmod 644 "$tmp"
    mv -- "$tmp" "$dest"
    note_change "updated Antigravity hooks in ~/.gemini/config/hooks.json"
}

# Merge non-default CLI preferences into ~/.gemini/antigravity-cli/settings.json.
# Runtime state (model, trustedWorkspaces, permissions) is preserved. Only
# non-default values belong here: agy uses sparse persistence and strips keys
# that match system defaults on startup.
ensure_antigravity_settings() {
    local dest="$HOME/.gemini/antigravity-cli/settings.json" tmp

    ensure_jq || return 0
    mkdir -p "${dest%/*}"
    tmp="$(mktemp "$dest.XXXXXX")"
    if ! { if [[ -s "$dest" ]]; then cat -- "$dest"; else printf '{}'; fi; } | jq '
        if type != "object" then error("not an object") else . end
        | . as $orig
        | .["$schema"] = "https://antigravity.google/schemas/v1/settings.json"
        | .clearScrollbackOnResize = false
        | .pickerGrouping = "grouped"
        | if . == $orig then empty else . end
        ' > "$tmp" 2>/dev/null; then
        _warn "Could not parse or merge ~/.gemini/antigravity-cli/settings.json — leaving Antigravity settings unchanged"
        rm -f -- "$tmp"
        return 0
    fi
    if [[ ! -s "$tmp" ]]; then
        rm -f -- "$tmp"
        return 0
    fi
    chmod 600 "$tmp"
    mv -- "$tmp" "$dest"
    note_change "updated Antigravity settings in ~/.gemini/antigravity-cli/settings.json"
}

install_ai_antigravity() {
    local ai_dir="$DOTFILES_DIR/ai" home="$HOME/.gemini/config"
    [[ -d "$ai_dir" ]] || { _warn "ai/ directory not found"; return 0; }
    ai_harness_enabled antigravity || return 0

    _info "Installing Antigravity CLI config from ai/..."
    mkdir -p "$home"

    link_ai_entries "$ai_dir/skills" "$home/skills"
    install_ai_agents antigravity "$home/agents"
    render_antigravity_rules "$ai_dir/rules" "$home/rules"
    ensure_antigravity_hooks
    ensure_antigravity_settings

    _success "Installed Antigravity CLI config"
}
