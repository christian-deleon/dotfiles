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

# Sync ~/.config/lumos/config.toml with any new options from the installed
# lumos.so (`lumos config sync`). No-op if lumos.so or config.toml is absent,
# Bash < 5, or the installed build predates `lumos config`.
sync_lumos_config() {
    local cfg="${LUMOS_CONFIG:-${XDG_CONFIG_HOME:-$HOME/.config}/lumos/config.toml}"
    [[ -f "$cfg" ]] || return 0

    local lib_so="$HOME/.local/lib/lumos/lumos.so"
    local bin_so="${DOTFILES_BIN_DIR:-$HOME/.local/bin}/lumos.so"

    local so=""
    if [[ -f "$lib_so" ]]; then
        so="$lib_so"
    fi
    if [[ -f "$bin_so" ]] && { [[ -z "$so" ]] || [[ "$bin_so" -nt "$so" ]]; }; then
        so="$bin_so"
    fi
    [[ -n "$so" ]] || return 0

    local b5 bash5=""
    for b5 in /opt/homebrew/bin/bash /usr/local/bin/bash "$(command -v bash 2>/dev/null || true)"; do
        [[ -n "$b5" && -x "$b5" ]] || continue
        if "$b5" -c '(( BASH_VERSINFO[0] >= 5 ))' 2>/dev/null; then
            bash5="$b5"
            break
        fi
    done
    [[ -n "$bash5" ]] || return 0

    # Older lumos releases (<= 0.3.1) lack `lumos config`; skip quietly.
    # shellcheck disable=SC2016
    if ! "$bash5" -c 'enable -f "$1" lumos 2>/dev/null && lumos config --help >/dev/null 2>&1' _ "$so"; then
        return 0
    fi

    local out rc=0
    # shellcheck disable=SC2016
    out="$("$bash5" -c 'enable -f "$1" lumos 2>/dev/null && lumos config sync' _ "$so" 2>&1)" || rc=$?
    if (( rc != 0 )); then
        _warn "Failed to sync lumos config: ${out:-exit $rc}"
        return 1
    fi

    case "$out" in
        "lumos: added "*|"lumos: created "*)
            note_change "${out#lumos: }"
            _info "$out"
            ;;
    esac
}
