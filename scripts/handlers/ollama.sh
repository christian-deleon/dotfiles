#!/bin/bash
# Ollama handler — referenced from manifest.yaml.
# Run by scripts/handler-run.sh. Uses helpers from scripts/handler-lib.sh: _info, _success, _warn, note_change.
#
# ollama.service is a system unit, so the tracked files are copied into /etc
# (a symlink into $HOME would break if the repo moves, and system units should
# not depend on a user's home).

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
        note_change "ollama.service: 64k context"
    fi

    if ! systemctl is-enabled --quiet ollama.service || ! systemctl is-active --quiet ollama.service; then
        sudo systemctl enable --now ollama.service || return 1
        note_change "enabled and started ollama.service"
    fi
    _success "Ollama service enabled with 64k context"
}
