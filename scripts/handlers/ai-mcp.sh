#!/bin/bash
# AI harness handlers — MCP config generation. Referenced from manifest.yaml.
# Sourced by scripts/lib.sh; part of the ai*.sh handler set (see ai.sh).

# Roster: ai/mcp-servers.json.tpl (command/args/env/url JSON, op:// refs).
# The active profile's `mcp.enable` picks the servers (else the roster's
# `default: true` ones) and `mcp.override` patches launch fields. A linked
# `dot agent` env may add agent-files/env/<name>/mcp.json; that file is merged
# onto the roster first (env and headers maps merge key by key) so work-only
# hosts and credential commands stay out of this repo. Each enabled harness
# gets exactly that set — hand toggles are reset on the next regen.
# Each writer records the names it wrote in ~/.cache/dotfiles/<h>-mcp-servers.

# Name of the dot-agent env linked into a harness instructions file.
# install.sh does not source scripts/dot/agent.sh, so this repeats the
# agent_env_current_name check instead of calling it.
mcp_linked_env() {
    local h target resolved rel env_dir="$DOTFILES_DIR/agent-files/env"
    [[ -d "$env_dir" ]] || return 1
    for h in "${AI_HARNESSES[@]}"; do
        target="$(ai_harness_instructions "$h")" || continue
        [[ -L "$target" ]] || continue
        resolved="$(readlink -f "$target" 2>/dev/null)" || continue
        [[ "$resolved" == "$env_dir/"* ]] || continue
        rel="${resolved#"$env_dir"/}"
        printf '%s\n' "${rel%%/*}"
        return 0
    done
    return 1
}

# Deep-merge an env mcp.json onto the roster. The overlay wins per field;
# env and headers maps merge key by key. Only launch fields are copied.
# Servers the roster does not define are dropped with a warning.
# $1 roster, $2 overlay, $3 dest.
mcp_merge_env_overlay() {
    local roster="$1" overlay="$2" dest="$3" unknown
    if ! jq -e 'type == "object"' "$overlay" >/dev/null 2>&1; then
        _warn "Env MCP overlay is not a JSON object: $overlay"
        return 1
    fi
    unknown="$(jq -r --slurpfile o "$overlay" '
        . as $roster
        | [ ($o[0] | keys[]) | select(. as $n | $roster | has($n) | not) ] | join(", ")
    ' "$roster")" || return 1
    [[ -n "$unknown" ]] && _warn "Env MCP overlay names not in the roster (ignored): $unknown"
    jq --slurpfile o "$overlay" '
        def pick:
            with_entries(select(.key | IN("command", "args", "env", "url", "headers", "type")));
        def merge_server($over):
            ($over | pick) as $over
            | . as $base
            | ($base + ($over | del(.env, .headers)))
            | .env = (($base.env // {}) + ($over.env // {}))
            | .headers = (($base.headers // {}) + ($over.headers // {}))
            | if ((.env // {}) | length) == 0 then del(.env) else . end
            | if ((.headers // {}) | length) == 0 then del(.headers) else . end;
        reduce ($o[0] | to_entries[]) as $e (.;
            if has($e.key) then .[$e.key] |= merge_server($e.value) else . end)
    ' "$roster" > "$dest"
}

# JSON array of enabled roster names. $1 roster file, $2 profile mcp JSON.
# Fails on a malformed mcp: block so callers stop before writing anything.
mcp_enabled_servers() {
    jq -ce --argjson p "$2" '
        . as $roster
        | if ($p | type) != "object" then error("mcp: must be a mapping")
          elif ($p.override // {} | type) != "object" then error("mcp.override must be a mapping")
          elif ($p | has("enable")) then
            if ($p.enable | type) != "array" then error("mcp.enable must be a list") else . end
            | [$p.enable[] | select(type == "string" and (. as $n | $roster | has($n)))]
          else
            [to_entries[] | select(.value.default == true) | .key]
          end
        | unique
    ' "$1"
}

# Warn about profile names the roster doesn't define.
mcp_warn_unknown() {
    local unknown
    unknown="$(jq -r --argjson p "$2" '
        . as $roster
        | [(($p.enable // [])[]), (($p.override // {}) | keys[])]
        | unique | map(select(. as $n | $roster | has($n) | not)) | join(", ")
    ' "$1" 2>/dev/null)" || return 0
    [[ -n "$unknown" ]] && _warn "Profile MCP names not in the roster (ignored): $unknown"
    return 0
}

# True when every name this harness was last given is still in its config.
mcp_written_ok() {
    local h="$1" written="$2" name cfg="" nl=$'\n'
    [[ -f "$written" ]] || return 1
    case "$h" in
        grok)
            [[ -f "$HOME/.grok/config.toml" ]] || return 1
            IFS= read -r -d '' cfg < "$HOME/.grok/config.toml" || true
            while IFS= read -r name; do
                [[ -n "$name" ]] || continue
                [[ "$nl$cfg$nl" == *"${nl}[mcp_servers.$name]$nl"* ]] || return 1
            done < "$written"
            ;;
        opencode | claude | antigravity)
            cfg="$HOME/.claude.json"
            [[ "$h" == opencode ]] && cfg="$HOME/.config/opencode/opencode.json"
            [[ "$h" == antigravity ]] && cfg="$HOME/.gemini/config/mcp_config.json"
            jq -e --rawfile names "$written" --arg h "$h" '
                (if $h == "opencode" then .mcp.servers else .mcpServers end) as $s
                | all($names | split("\n")[] | select(. != ""); . as $n | $s[$n] != null)
            ' "$cfg" >/dev/null 2>&1
            ;;
    esac
}

write_grok_mcp() {
    local resolved="$1" written="$2"
    local cfg="$HOME/.grok/config.toml"
    local merger="$DOTFILES_DIR/ai/scripts/merge-grok-mcp.py"
    local enabled_file out

    mkdir -p "$HOME/.grok"
    enabled_file="$(mktemp)"
    jq -c 'keys' "$resolved" > "$enabled_file"
    if out="$(python3 "$merger" "$cfg" --mcp "$resolved" --enabled "$enabled_file")"; then
        rm -f -- "$enabled_file"
        jq -r 'keys[]' "$resolved" > "$written"
        if [[ -n "$out" ]]; then
            note_change "updated Grok MCP servers"
            _success "Updated Grok MCP servers in ~/.grok/config.toml"
        fi
        return 0
    fi
    rm -f -- "$enabled_file"
    _warn "Failed to merge Grok MCP servers into ~/.grok/config.toml"
    return 1
}

write_opencode_mcp() {
    local resolved="$1" written="$2"
    local oc_cfg="$HOME/.config/opencode/opencode.json"
    local oc_tpl="${oc_cfg%.json}.json.tpl"
    local oc_mcp tmp

    if [[ ! -f "$oc_cfg" && -f "$oc_tpl" ]]; then
        cp "$oc_tpl" "$oc_cfg"
    fi
    if ! jq -e 'type == "object"' "$oc_cfg" >/dev/null 2>&1; then
        _warn "Could not parse opencode.json — leaving OpenCode MCP unchanged"
        return 1
    fi

    if ! oc_mcp="$(jq -e '
        map_values(
            if (.type == "http" or .type == "sse" or .type == "streamable-http" or .type == "remote") then
                {type: "remote", url}
                + (if .headers then {headers, oauth: false} else {} end)
                + (if has("oauth") then {oauth} else {} end)
            else
                {type: "local", command: ([.command] + (.args // []))}
                + (if .env then {environment: .env} else {} end)
            end
        )
        | {mcp: {servers: .}}
    ' "$resolved")"; then
        _warn "Failed to build OpenCode MCP servers"
        return 1
    fi
    tmp="$(mktemp "$oc_cfg.XXXXXX")"
    if ! jq -se '(.[0] | del(.mcp)) * .[1]' "$oc_cfg" <(printf '%s\n' "$oc_mcp") > "$tmp"; then
        rm -f -- "$tmp"
        _warn "Failed to merge OpenCode MCP servers into opencode.json"
        return 1
    fi
    jq -r 'keys[]' "$resolved" > "$written"
    if cmp -s -- "$tmp" "$oc_cfg"; then
        rm -f -- "$tmp"
        return 0
    fi
    chmod 600 "$tmp"
    mv -- "$tmp" "$oc_cfg"
    note_change "updated OpenCode MCP servers"
    _OPENCODE_RELOAD=1
    _success "Updated OpenCode MCP servers in opencode.json"
}

# Merge into ~/.claude.json mcpServers. Every roster name (plus anything we
# wrote before) is managed: dropped unless enabled. Servers added by hand
# stay. Running Claude sessions rewrite this file (OAuth, project state) and
# it outgrows ARG_MAX, so stream it through jq, skip no-op writes, and give up
# if it changed mid-merge rather than clobber Claude's write.
write_claude_mcp() {
    local resolved="$1" written="$2"
    local roster="$DOTFILES_DIR/ai/mcp-servers.json.tpl"
    local cfg="$HOME/.claude.json"
    local before="" tmp prev_json="[]"

    if [[ -f "$written" ]]; then
        prev_json="$(jq -R . "$written" | jq -s .)"
    fi

    if [[ -f "$cfg" ]]; then
        if ! jq -e 'type == "object"' "$cfg" >/dev/null 2>&1; then
            _warn "Could not parse ~/.claude.json — leaving Claude MCP unchanged"
            return 1
        fi
        before="$(sha256sum < "$cfg")"
    fi

    tmp="$(mktemp "$cfg.XXXXXX")"
    if ! { if [[ -f "$cfg" ]]; then cat -- "$cfg"; else printf '{}'; fi; } | jq \
        --slurpfile resolved "$resolved" \
        --slurpfile roster "$roster" \
        --argjson prev "$prev_json" \
        '
        (($roster[0] | keys) + $prev) as $managed
        | .mcpServers = (
            ((.mcpServers // {}) | with_entries(select(.key as $k | ($managed | index($k)) | not)))
            + (
                $resolved[0]
                | map_values(
                    (.type // (if .url then "http" else "stdio" end)) as $t
                    | if $t == "sse" or $t == "http" or $t == "streamable-http" or $t == "remote" then
                        {type: (if $t == "sse" then "sse" else "http" end), url}
                        + (if .headers then {headers} else {} end)
                      else
                        {type: "stdio", command}
                        + (if .args then {args} else {} end)
                        + (if .env then {env} else {} end)
                      end
                  )
              )
          )
        ' > "$tmp"; then
        _warn "Failed to merge Claude MCP servers into ~/.claude.json"
        rm -f -- "$tmp"
        return 1
    fi

    if [[ -f "$cfg" ]] && jq -e --slurpfile new "$tmp" \
        '.mcpServers == $new[0].mcpServers' "$cfg" >/dev/null 2>&1; then
        rm -f -- "$tmp"
    elif [[ -n "$before" && "$(sha256sum < "$cfg")" != "$before" ]]; then
        _warn "Claude rewrote ~/.claude.json during the merge — rerun 'dot mcp-regen'"
        rm -f -- "$tmp"
        return 1
    else
        chmod 600 "$tmp"
        mv -- "$tmp" "$cfg"
        note_change "updated Claude MCP servers"
        _success "Updated Claude MCP servers in ~/.claude.json"
    fi

    jq -r 'keys[]' "$resolved" > "$written"
}

# Merge into ~/.gemini/config/mcp_config.json the same way as Claude's:
# roster names (and anything written before) are managed, servers added by
# hand stay. agy creates the file empty, so an empty file counts as {}.
write_antigravity_mcp() {
    local resolved="$1" written="$2"
    local roster="$DOTFILES_DIR/ai/mcp-servers.json.tpl"
    local cfg="$HOME/.gemini/config/mcp_config.json"
    local tmp prev_json="[]"

    if [[ -f "$written" ]]; then
        prev_json="$(jq -R . "$written" | jq -s .)"
    fi
    if [[ -s "$cfg" ]] && ! jq -e 'type == "object"' "$cfg" >/dev/null 2>&1; then
        _warn "Could not parse ~/.gemini/config/mcp_config.json — leaving Antigravity MCP unchanged"
        return 1
    fi

    mkdir -p "${cfg%/*}"
    tmp="$(mktemp "$cfg.XXXXXX")"
    if ! { if [[ -s "$cfg" ]]; then cat -- "$cfg"; else printf '{}'; fi; } | jq \
        --slurpfile resolved "$resolved" \
        --slurpfile roster "$roster" \
        --argjson prev "$prev_json" \
        '
        (($roster[0] | keys) + $prev) as $managed
        | .mcpServers = (
            ((.mcpServers // {}) | with_entries(select(.key as $k | ($managed | index($k)) | not)))
            + (
                $resolved[0]
                | map_values(
                    if .url then
                        {url} + (if .headers then {headers} else {} end)
                    else
                        {command}
                        + (if .args then {args} else {} end)
                        + (if .env then {env} else {} end)
                    end
                  )
              )
          )
        ' > "$tmp"; then
        _warn "Failed to merge Antigravity MCP servers into ~/.gemini/config/mcp_config.json"
        rm -f -- "$tmp"
        return 1
    fi

    jq -r 'keys[]' "$resolved" > "$written"
    if [[ -s "$cfg" ]] && jq -e --slurpfile new "$tmp" '. == $new[0]' "$cfg" >/dev/null 2>&1; then
        rm -f -- "$tmp"
        return 0
    fi
    chmod 600 "$tmp"
    mv -- "$tmp" "$cfg"
    note_change "updated Antigravity MCP servers"
    _success "Updated Antigravity MCP servers in ~/.gemini/config/mcp_config.json"
}

generate_mcp_configs() {
    local mcp_src="$DOTFILES_DIR/ai/mcp-servers.json.tpl"
    local force="${FORCE_MCP_REGEN:-false}"
    local cache_dir="$HOME/.cache/dotfiles"
    local hash_file="$cache_dir/mcp-servers.hash"
    local -a harnesses=()
    local h

    if [[ ! -f "$mcp_src" ]]; then
        _warn "Shared MCP config not found: $mcp_src"
        return 0
    fi
    ensure_jq || return 0
    _profile_json_load

    while IFS= read -r h; do
        [[ -n "$h" ]] || continue
        if [[ "$h" == opencode && ! -d "$HOME/.config/opencode" ]]; then
            _info "~/.config/opencode not stowed yet — skipping OpenCode MCP"
            continue
        fi
        harnesses+=("$h")
    done < <(ai_enabled_harnesses)
    if ((${#harnesses[@]} == 0)); then
        _info "No AI harness enabled — skipping MCP config"
        return 0
    fi

    local profile_mcp enabled_json current_hash env_name="" env_mcp=""
    profile_mcp="$(profile_mcp_json)" || profile_mcp='{}'
    env_name="$(mcp_linked_env)" || true
    if [[ -n "$env_name" && -f "$DOTFILES_DIR/agent-files/env/$env_name/mcp.json" ]]; then
        env_mcp="$DOTFILES_DIR/agent-files/env/$env_name/mcp.json"
    fi
    mcp_warn_unknown "$mcp_src" "$profile_mcp"
    if ! enabled_json="$(mcp_enabled_servers "$mcp_src" "$profile_mcp")"; then
        _warn "Profile mcp: block is malformed — leaving MCP configs unchanged"
        return 0
    fi
    current_hash="$({
        sha256sum < "$mcp_src"
        if [[ -n "$env_mcp" ]]; then sha256sum < "$env_mcp"; else printf 'no-env-mcp\n'; fi
        jq -cS . <<<"$profile_mcp"
        printf '%s\n' "${harnesses[@]}"
    } | sha256sum | awk '{print $1}')"

    if [[ "$force" != true && -f "$hash_file" && "$(<"$hash_file")" == "$current_hash" ]]; then
        local fresh=1
        for h in "${harnesses[@]}"; do
            mcp_written_ok "$h" "$cache_dir/$h-mcp-servers" || { fresh=0; break; }
        done
        if ((fresh)); then
            _info "MCP config unchanged — skipping 1Password injection"
            return 0
        fi
    fi

    local work
    work="$(mktemp -d)"
    # shellcheck disable=SC2064 # expand now: $work is local
    trap "rm -rf -- '$work'" RETURN

    # The linked env's mcp.json (private submodule) merges onto the roster
    # before the profile picks servers, so its hosts and credential commands
    # are what get written. A missing file leaves the roster unchanged.
    local roster="$mcp_src"
    if [[ -n "$env_mcp" ]]; then
        if ! mcp_merge_env_overlay "$mcp_src" "$env_mcp" "$work/roster.json"; then
            _warn "Could not merge $env_mcp — leaving MCP configs unchanged"
            return 0
        fi
        roster="$work/roster.json"
    fi

    # Overrides apply to the template, so their $HOME / op:// values resolve
    # too; filtering first means unused servers' secrets are never fetched.
    # Shell-style $HOME (JSON can't), e.g. flux-operator-mcp's KUBECONFIG, is
    # expanded here, before injection, so a secret's own text is never edited.
    if ! jq --argjson enabled "$enabled_json" --argjson p "$profile_mcp" --arg home "$HOME" '
        ($p.override // {}) as $ov
        | with_entries(select(.key as $k | $enabled | index($k)))
        | with_entries(
            .key as $k
            | if $ov[$k] then
                .value = (
                    (.value
                     | if ($ov[$k] | has("command")) and ($ov[$k] | has("args") | not)
                       then del(.args) else . end)
                    + ($ov[$k] | with_entries(select(.key
                        | IN("command", "args", "env", "url", "headers", "type"))))
                )
              else . end
          )
        | walk(if type == "string" then gsub("\\$HOME"; $home) else . end)
    ' "$roster" > "$work/selected.json"; then
        _warn "Could not apply the profile's MCP overrides — leaving MCP configs unchanged"
        return 0
    fi

    drop_op_servers() {
        local src="$1" dst="$2"
        local dropped
        dropped="$(jq -r 'to_entries | map(select(.value | tostring | contains("op://")) | .key) | join(", ")' "$src")"
        [[ -n "$dropped" ]] && _warn "Skipping MCP servers that need 1Password: $dropped"
        jq 'with_entries(select(.value | tostring | contains("op://") | not))' "$src" > "$dst"
    }

    if command -v op &>/dev/null; then
        _info "Injecting MCP secrets via 1Password..."
        if ! op_inject_multi "$work/selected.json" "$work/resolved.json"; then
            _warn "1Password injection failed — falling back to keyless servers only"
            drop_op_servers "$work/selected.json" "$work/resolved.json"
        fi
    else
        _warn "1Password CLI not installed — MCP servers needing secrets will be skipped"
        drop_op_servers "$work/selected.json" "$work/resolved.json"
    fi

    if ! jq -e 'type == "object"' "$work/resolved.json" >/dev/null 2>&1; then
        _warn "MCP secret resolution produced no config — leaving MCP configs unchanged"
        return 0
    fi

    # The hash is saved only when every harness took the write, so a failed
    # one is retried on the next run instead of looking fresh.
    local failed=0
    mkdir -p "$cache_dir"
    for h in "${harnesses[@]}"; do
        "write_${h}_mcp" "$work/resolved.json" "$cache_dir/$h-mcp-servers" || failed=1
    done
    if ((failed)); then
        rm -f -- "$hash_file"
    else
        printf '%s' "$current_hash" > "$hash_file"
    fi

    # One reload covers both opencode.json writers: when the OpenCode
    # install has not run yet in this process, run it first so its own write
    # lands before the reload instead of triggering a second one.
    if [[ "${_OPENCODE_RELOAD:-0}" == 1 ]]; then
        run_once install_ai_opencode
        reload_opencode_service
    fi
}
