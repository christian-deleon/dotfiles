#!/bin/bash
# Ollama handler — referenced from manifest.yaml.
# Run by scripts/handler-run.sh. Uses helpers from scripts/handler-lib.sh: _info, _success, _warn, note_change.
#
# ollama.service is a system unit, so the tracked files are copied into /etc
# (a symlink into $HOME would break if the repo moves, and system units should
# not depend on a user's home).

# The draft predictor slows a model that spills out of GPU memory, and only a
# model parameter turns it off. `ollama pull` restores it.
ollama_disable_draft() {
    local model=qwen4:35b-a3b params modelfile status=0

    for _ in 1 2 3 4 5 6 7 8 9 10; do
        ollama list &>/dev/null && break
        sleep 1
    done
    # A model that is not pulled yet is picked up on a later run.
    params=$(ollama show --parameters "$model" 2>/dev/null) || return 0
    grep -Eq '^draft_num_predict +0$' <<<"$params" && return 0

    modelfile=$(mktemp) || return 1
    printf 'FROM %s\nPARAMETER draft_num_predict 0\n' "$model" >"$modelfile"
    ollama create "$model" -f "$modelfile" &>/dev/null || status=1
    rm -f "$modelfile"
    if ((status)); then
        _warn "Could not turn off the draft predictor for $model"
        return 1
    fi
    note_change "ollama: draft predictor off for $model"
}

install_ollama_service() {
    local src_dir="$DOTFILES_DIR/ollama"
    local changed=0 pair src dest

    if ! command -v systemctl &>/dev/null; then
        _info "systemctl not found; skipping ollama.service setup"
        return 0
    fi

    for pair in \
        "ollama-context.conf:/etc/ollama-context.conf" \
        "systemd/ollama.service.d/context-length.conf:/etc/systemd/system/ollama.service.d/context-length.conf"; do
        src=${pair%%:*}
        dest=${pair#*:}
        if [[ ! -f $src_dir/$src ]]; then
            _warn "Ollama file not found: $src_dir/$src"
            return 1
        fi
        if ! cmp -s "$src_dir/$src" "$dest"; then
            sudo install -D -m 644 "$src_dir/$src" "$dest" || return 1
            changed=1
        fi
    done

    if ((changed)); then
        sudo systemctl daemon-reload || return 1
        sudo systemctl try-restart ollama.service || _warn "Could not restart ollama.service"
        note_change "ollama.service: updated settings"
    fi

    if ! systemctl is-enabled --quiet ollama.service || ! systemctl is-active --quiet ollama.service; then
        sudo systemctl enable --now ollama.service || return 1
        note_change "enabled and started ollama.service"
    fi
    ollama_disable_draft || return 1
    _success "Ollama service configured"
}
