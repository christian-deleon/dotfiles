# shellcheck shell=bash
# Shell runtime handlers.

install_macos_bash() {
    if [[ "$OSTYPE" != darwin* ]]; then
        return 0
    fi
    if ! command -v brew >/dev/null 2>&1; then
        _warn "Homebrew not found — cannot install modern Bash on macOS"
        return 1
    fi

    local pkg
    for pkg in bash bash-completion@2; do
        if brew list "$pkg" >/dev/null 2>&1; then
            _info "$pkg already installed"
        else
            _info "Installing $pkg via Homebrew..."
            brew install "$pkg" || return 1
            note_change "installed Homebrew $pkg"
            _success "$pkg installed"
        fi
    done
}
