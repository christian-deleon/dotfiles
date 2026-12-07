#!/bin/bash
# AI harness handlers — shared helpers: links, per-job models, agent rendering.
# Harness adapters live beside it: ai-grok.sh, ai-opencode.sh, ai-claude.sh,
# ai-antigravity.sh, ai-mcp.sh.
#
# Sourced by scripts/lib.sh. Uses its helpers (_info/_success/_warn/_error,
# link_file, clean_ai_symlinks, op_inject_multi, ensure_jq) and the harness
# registry in scripts/lib/data.sh (AI_HARNESSES, ai_harness_enabled, …).
#
# Grok, OpenCode, Claude Code, and Antigravity are peers: each adapter
# translates straight from ai/ into its own tree and never reads another
# harness's files.

# Make directory $1 link <basename> -> path for each path in _AI_LINK_SRCS,
# then drop every other link into ai/. Links that are already right are kept,
# so running sessions never see an entry vanish. A real file in the way is
# left alone with warning $2. When two sources share a basename the last wins.
_ai_sync_links() {
    local dest="$1" collision="$2" src name d i made=0 keep="" nl=$'\n'
    [[ -d "$dest" ]] || mkdir -p "$dest"
    for ((i = ${#_AI_LINK_SRCS[@]} - 1; i >= 0; i--)); do
        src="${_AI_LINK_SRCS[i]}"
        name="${src##*/}"
        case "$nl$keep" in *"$nl$name$nl"*) continue ;; esac
        d="$dest/$name"
        if [[ -L "$d" ]]; then
            if [[ "$d" -ef "$src" ]]; then
                keep+="$name$nl"
                continue
            fi
        elif [[ -e "$d" ]]; then
            _warn "$collision: $d"
            continue
        fi
        ln -snf "$src" "$d"
        keep+="$name$nl"
        made=$((made + 1))
    done
    clean_ai_symlinks "$dest" "$keep"
    ((made == 0)) || note_change "linked $made in ~/${dest#"$HOME"/}"
}

# Symlink each child of $1 into $2. Skips .gitkeep and Claude's reserved
# skills/synced dir.
link_ai_entries() {
    local src_dir="$1" dest_dir="$2" item name
    local -a _AI_LINK_SRCS=()

    [[ -d "$src_dir" ]] || return 0
    for item in "$src_dir"/*; do
        [[ -e "$item" ]] || continue
        name="${item##*/}"
        [[ "$name" == "synced" || "$name" == ".gitkeep" ]] && continue
        _AI_LINK_SRCS+=("$item")
    done
    _ai_sync_links "$dest_dir" "Path already exists, skipping"
}

# Flatten ai/rules/**/*.md into $2/<basename>.md — Grok and Claude scan one
# level of their rules dir, not nested category dirs.
link_ai_rules_flat() {
    local src="$1" dest="$2" f
    local -a _AI_LINK_SRCS=()

    [[ -d "$src" ]] || return 0
    while IFS= read -r -d '' f; do
        _AI_LINK_SRCS+=("$f")
    done < <(find "$src" -name '*.md' -type f -print0 | sort -z)
    _ai_sync_links "$dest" "Rule name collision, skipping"
}

# ─── Models per job ───────────────────────────────────────────────────────────
#
# ai/models.yaml maps each job to a model and effort per harness. The active
# profile's `models:` block replaces single job+harness entries. The merged
# table is written as JSON for agent rendering and `wto new -j`.

ai_models_file() {
    printf '%s\n' "${XDG_STATE_HOME:-$HOME/.local/state}/dotfiles/ai-models.json"
}

# Write the merged table and set AI_MODELS_TABLE to its path, once per
# active profile. Call it directly, not in $(…), so the result is kept. Fails
# (writing nothing) when ai/models.yaml or the profile block is malformed.
ai_models_resolve() {
    local out base profile merged
    _profile_json_load
    if [[ -n "${AI_MODELS_TABLE:-}" && "${_AI_MODELS_KEY:-}" == "$_PROFILE_JSON_KEY" ]]; then
        return 0
    fi
    AI_MODELS_TABLE=""
    out="$(ai_models_file)"
    ensure_jq || return 1
    data_load_models || return 1
    base="$_MODELS_JSON"
    profile="$(profile_models_json)" || profile='{}'
    if ! merged="$(jq -cne --argjson b "$base" --argjson p "$profile" '
        def table: type == "object" and all(.[]; type == "object" and all(.[];
            type == "object" and (.model | type) == "string"
            and ((.effort // "") | type) == "string"
            and ((.cli_model // "") | type) == "string"));
        if ($b | table) and ($p | table) then
            reduce ($p | to_entries[]) as $j ($b; .[$j.key] = ((.[$j.key] // {}) + $j.value))
        else error("bad table") end
    ')"; then
        _warn "ai/models.yaml or the profile's models: block is malformed — every entry needs a model"
        return 1
    fi
    mkdir -p "$(dirname "$out")"
    if [[ ! -f "$out" ]] || [[ "$(<"$out")" != "$merged" ]]; then
        printf '%s\n' "$merged" > "$out"
    fi
    AI_MODELS_TABLE="$out"
    _AI_MODELS_KEY="$_PROFILE_JSON_KEY"
}

# First line of every agent file rendered below; marks it as ours to replace.
AI_RENDERED_MARK='# Rendered by the dotfiles installer from ai/agents/'

# $1 agent file. Sets REPLY to its `job:` value, if any, without forking.
agent_job() {
    local line v nl=$'\n' first=1
    REPLY=""
    while IFS= read -r line || [[ -n "$line" ]]; do
        if ((first)); then
            [[ "$line" == "---" ]] || break
            first=0
            continue
        fi
        [[ "$line" == "---" ]] && break
        [[ "$line" == job:* ]] || continue
        v="${line#job:}"
        v="${v#"${v%%[![:space:]]*}"}"
        v="${v//\"/}"
        REPLY+="${v//\'/}$nl"
    done < "$1"
    while [[ "$REPLY" == *"$nl" ]]; do REPLY="${REPLY%"$nl"}"; done
}

# Frontmatter keys harness $1 rejects or translates: agy skips an agent whose
# tools: is Claude's comma string or whose hooks: is Claude's shape, and uses
# mainAgent: false instead of OpenCode's mode: subagent.
agent_drop_keys() {
    case "$1" in
        antigravity) REPLY="tools hooks mode" ;;
        *) REPLY="" ;;
    esac
}

# True when agent $1's frontmatter has a top-level key from list $2.
agent_has_key() {
    local line k first=1
    [[ -n "$2" ]] || return 1
    while IFS= read -r line || [[ -n "$line" ]]; do
        if ((first)); then
            [[ "$line" == "---" ]] || return 1
            first=0
            continue
        fi
        [[ "$line" == "---" ]] && return 1
        for k in $2; do
            [[ "$line" == "$k:"* ]] && return 0
        done
    done < "$1"
    return 1
}

# Set REPLY to agent $1 rendered with model $2 and effort $3 (empty: inherit
# the session's), without the top-level keys in list $4 and their blocks.
# When `mode` is in $4 and set to `subagent`, emits `mainAgent: false` for
# Antigravity so subagent helpers stay out of the primary agent picker.
render_agent() {
    local file="$1" model="$2" effort="$3" drop="${4:-}" line k nl=$'\n' n=0 fm=0 skip=0 subagent_only=0
    REPLY=""
    while IFS= read -r line || [[ -n "$line" ]]; do
        n=$((n + 1))
        if ((n == 1)) && [[ "$line" == "---" ]]; then
            REPLY+="$line$nl$AI_RENDERED_MARK${file##*/}; edit that file and ai/models.yaml, then run dot update.$nl"
            fm=1
            continue
        fi
        if ((fm)); then
            if [[ "$line" == "---" ]]; then
                ((subagent_only)) && REPLY+="mainAgent: false$nl"
                [[ -n "$model" ]] && REPLY+="model: \"$model\"$nl"
                [[ -n "$effort" ]] && REPLY+="effort: \"$effort\"$nl"
                fm=0
            else
                if ((skip)); then
                    case "$line" in ' '* | $'\t'* | '- '* | '') continue ;; esac
                    skip=0
                fi
                case "$line" in job:* | model:* | effort:*) continue ;; esac
                for k in $drop; do
                    if [[ "$line" == "$k:"* ]]; then
                        if [[ "$k" == mode && "$line" == *subagent* ]]; then
                            subagent_only=1
                        fi
                        skip=1
                    fi
                done
                ((skip)) && continue
            fi
        fi
        REPLY+="$line$nl"
    done < "$file"
}

# Agents without a job are symlinked; agents with one, or with a key harness
# $1 rejects, are rendered for it into $2, since each harness names its
# models differently. A rendered file is rewritten only when it changes, and
# kept as is when the models table cannot be resolved.
install_ai_agents() {
    local h="$1" dest="$2" src="$DOTFILES_DIR/ai/agents"
    local f name cur line2 models="" entry model effort tmp nl=$'\n' tab=$'\t'
    local jobs="" rendered=0 resolved=0 i drop
    local -a _AI_LINK_SRCS=() job_files=() job_names=()
    [[ -d "$src" ]] || return 0
    [[ -d "$dest" ]] || mkdir -p "$dest"
    agent_drop_keys "$h"
    drop="$REPLY"

    for f in "$src"/*.md; do
        [[ -f "$f" ]] || continue
        agent_job "$f"
        if [[ -z "$REPLY" ]] && ! agent_has_key "$f" "$drop"; then
            _AI_LINK_SRCS+=("$f")
        else
            job_files+=("$f")
            job_names+=("$REPLY")
            jobs+="${f##*/}$nl"
        fi
    done

    # Rendered files whose source is gone or no longer has a job.
    for f in "$dest"/*.md; do
        [[ -f "$f" && ! -L "$f" ]] || continue
        case "$nl$jobs" in *"$nl${f##*/}$nl"*) continue ;; esac
        line2=""
        { IFS= read -r _ && IFS= read -r line2; } < "$f" || true
        if [[ "$line2" == "$AI_RENDERED_MARK"* ]]; then
            rm -f -- "$f"
            note_change "removed ~/${f#"$HOME"/}"
        fi
    done

    _ai_sync_links "$dest" "Path already exists, skipping"
    ((${#job_files[@]})) || return 0

    if ai_models_resolve; then
        resolved=1
        models="$(jq -r --arg h "$h" 'to_entries[] | select(.value[$h] != null)
            | "\(.key)\t\(.value[$h].model)\t\(.value[$h].effort // "")"' "$AI_MODELS_TABLE")" || resolved=0
    fi
    if ((!resolved)); then
        _warn "Skipping job agents for $h — keeping their last rendered files"
        return 0
    fi

    for ((i = 0; i < ${#job_files[@]}; i++)); do
        f="${job_files[i]}"
        name="${f##*/}"
        if [[ -e "$dest/$name" && ! -L "$dest/$name" ]]; then
            line2=""
            { IFS= read -r _ && IFS= read -r line2; } < "$dest/$name" || true
            if [[ "$line2" != "$AI_RENDERED_MARK"* ]]; then
                _warn "Path already exists, skipping: $dest/$name"
                continue
            fi
        fi
        model="" effort="" entry="$nl$models$nl"
        case "$entry" in
            *"$nl${job_names[i]}$tab"*)
                entry="${entry#*"$nl${job_names[i]}$tab"}"
                entry="${entry%%"$nl"*}"
                model="${entry%%"$tab"*}"
                effort="${entry#*"$tab"}"
                ;;
            *)
                [[ -z "${job_names[i]}" ]] \
                    || _warn "Agent ${name%.md}: job '${job_names[i]}' has no $h entry in ai/models.yaml — it inherits the session's model"
                ;;
        esac
        [[ "$h" == antigravity ]] && effort=""
        render_agent "$f" "$model" "$effort" "$drop"
        cur=""
        if [[ -f "$dest/$name" && ! -L "$dest/$name" ]]; then
            IFS= read -r -d '' cur < "$dest/$name" || true
            [[ "$cur" == "$REPLY" ]] && continue
        fi
        tmp="$dest/.$name.$$"
        if printf '%s' "$REPLY" > "$tmp" && chmod 644 "$tmp" && mv -f -- "$tmp" "$dest/$name"; then
            rendered=$((rendered + 1))
        else
            rm -f -- "$tmp"
            _warn "Could not render $dest/$name"
        fi
    done
    ((rendered == 0)) || note_change "rendered $rendered agents in ~/${dest#"$HOME"/}"
}

