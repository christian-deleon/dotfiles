#!/bin/bash
# Ollama handler — referenced from manifest.yaml.
# Sourced by scripts/lib.sh. Uses helpers: _info, _success, _warn, note_change.
#
# The Arch package ships ollama.service as a system unit, so the tracked
# drop-in is copied into /etc (a symlink into $HOME would break if the repo
# moves, and system units should not depend on a user's home).

install_ollama_service() {
    local src="$DOTFILES_DIR/ollama/systemd/ollama.service.d/context-length.conf"
    local dest=/etc/systemd/system/ollama.service.d/context-length.conf

    if ! command -v systemctl &>/dev/null; then
        _info "systemctl not found; skipping ollama.service setup"
        return 0
    fi
    if [[ ! -f $src ]]; then
        _warn "Ollama drop-in not found: $src"
        return 1
    fi

    if ! cmp -s "$src" "$dest"; then
        sudo install -D -m 644 "$src" "$dest" || return 1
        sudo systemctl daemon-reload || return 1
        sudo systemctl try-restart ollama.service || _warn "Could not restart ollama.service"
        note_change "ollama.service: 64k context drop-in"
    fi

    if ! systemctl is-enabled --quiet ollama.service; then
        sudo systemctl enable --now ollama.service || return 1
        note_change "enabled ollama.service"
    fi
    _success "Ollama service enabled with 64k context"
}
