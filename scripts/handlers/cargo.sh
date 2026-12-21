#!/bin/bash
# Cargo config handler — referenced from manifest.yaml.
# Run by scripts/handler-run.sh. Uses helpers from scripts/handler-lib.sh: link_file, _success.
#
# Cargo reads $CARGO_HOME/config.toml (default ~/.cargo/config.toml), which
# sits outside ~/.config/, so type:stow (which targets ~/.config/<pkg>) does
# not fit. The handler symlinks the tracked file into ~/.cargo/ directly.

install_cargo_config() {
    local src="$DOTFILES_DIR/cargo/.cargo/config.toml"
    local dest="$HOME/.cargo/config.toml"

    if [[ ! -f "$src" ]]; then
        _warn "cargo config not found: $src"
        return 1
    fi

    mkdir -p "$HOME/.cargo"
    link_file "$src" "$dest"
    _success "Installed cargo config"
}

install_cargo_sweep_timer() {
    install_user_timer cargo-sweep/systemd cargo-sweep-athenis
}
