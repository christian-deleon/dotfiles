#!/bin/bash
# Neovim post-install handler — referenced from manifest.yaml.

# Install lazygit + delta binaries and stow lazygit config alongside neovim.
# Lazygit is bundled with neovim because the LazyVim config uses it.
install_neovim_extras() {
    _info "Installing neovim extras (lazygit, delta, lazygit config)..."

    "$DOTFILES_DIR/bin/dot" self install --tools-only lazygit delta || true

    if [[ -d "$DOTFILES_DIR/lazygit" ]]; then
        "$DOTFILES_DIR/bin/dot" self install lazygit || _warn "Failed to stow lazygit"
    else
        _warn "lazygit config not found in dotfiles — skipping"
    fi

    _success "Neovim extras installed"
}
