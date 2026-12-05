#!/bin/bash
# AI harness handlers — Claude Code. Referenced from manifest.yaml.
# Sourced by scripts/lib.sh; part of the ai*.sh handler set (see ai.sh).

# Merge the ai/hooks registrations and blank attribution into Claude's live
# settings.json. Idempotent. Does not replace the file — Claude stores
# permissions and model choice there. Every hook pointing into ai/hooks is
# dropped and the wanted set re-added, so a renamed or retired script leaves no
# entry behind; hooks from other tools are kept. Notification skips idle_prompt:
# it repeats the Stop toast ~60s after a turn. PreToolUse on AskUserQuestion
# marks the session blocked so `wto send` does not type into the question.
# StopFailure replaces Stop when a turn ends on an API error, so it marks the
# session idle too.
# Empty attribution strings keep Claude out of commit trailers and PR bodies;
# sessionUrl drops the Claude-Session trailer from cloud sessions.
ensure_claude_settings() {
    local dest="$HOME/.claude/settings.json"
    local hooks_dir="$DOTFILES_DIR/ai/hooks"
    local tmp

    ensure_jq || return 0
    if [[ ! -f "$dest" ]]; then
        printf '{}\n' > "$dest"
    fi

    # Prints nothing when the merge leaves the settings as they are.
    tmp="$(mktemp "$dest.XXXXXX")"
    if ! jq --arg dir "$hooks_dir" '
        if type != "object" then error("not an object") else . end
        | . as $orig
        | def cmd($script): {type: "command", command: ($dir + "/" + $script)};
        def group($matcher; $hooks):
          {hooks: $hooks} + (if $matcher == "" then {} else {matcher: $matcher} end);
        def ours: ((.command // "") | startswith($dir + "/"));
        [
          ["SessionStart", group(""; [cmd("session_state.sh idle")])],
          ["UserPromptSubmit", group(""; [cmd("user_prompt_submit_clear.sh"), cmd("session_state.sh working")])],
          ["PreToolUse", group("AskUserQuestion"; [cmd("session_state.sh blocked")])],
          ["PostToolUse", group(""; [cmd("session_state.sh working")])],
          ["Stop", group(""; [cmd("stop_notify.sh"), cmd("session_state.sh idle"), cmd("issue_close_gate.sh")])],
          ["StopFailure", group(""; [cmd("session_state.sh idle")])],
          ["Notification", group("permission_prompt|elicitation_dialog";
            [cmd("notification_notify.sh"), cmd("session_state.sh blocked")])],
          ["SessionEnd", group(""; [cmd("session_state.sh exited")])]
        ] as $wanted
        | .hooks = ((.hooks // {})
            | map_values(map(.hooks |= map(select(ours | not))) | map(select((.hooks | length) > 0)))
            | with_entries(select(.value | length > 0)))
        | reduce $wanted[] as $w (.; .hooks[$w[0]] = ((.hooks[$w[0]] // []) + [$w[1]]))
        | .attribution = ((.attribution // {}) + {commit: "", pr: "", sessionUrl: false})
        | if . == $orig then empty else . end
        ' "$dest" > "$tmp" 2>/dev/null; then
        _warn "Could not parse or merge ~/.claude/settings.json — leaving Claude settings unchanged"
        rm -f -- "$tmp"
        return 0
    fi
    if [[ ! -s "$tmp" ]]; then
        rm -f -- "$tmp"
        return 0
    fi
    mv -- "$tmp" "$dest"
    note_change "updated Claude hooks in ~/.claude/settings.json"
}

# Never runs where the profile leaves Claude out, so ~/.claude is not created
# on machines that must not have it.
install_ai_claude() {
    local ai_dir="$DOTFILES_DIR/ai"
    [[ -d "$ai_dir" ]] || { _warn "ai/ directory not found"; return 0; }
    ai_harness_enabled claude || return 0

    _info "Installing Claude Code config from ai/..."
    mkdir -p "$HOME/.claude"

    link_ai_entries "$ai_dir/skills" "$HOME/.claude/skills"
    install_ai_agents claude "$HOME/.claude/agents"
    link_ai_rules_flat "$ai_dir/rules" "$HOME/.claude/rules"
    ensure_claude_settings

    _success "Installed Claude Code config"
}

