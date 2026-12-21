# shellcheck shell=bash
# Helpers for the bash handlers in scripts/handlers/, sourced by handler-run.sh.
# Only definitions, bash 3.2-safe (macOS /bin/bash).

if [[ -t 1 ]]; then
    _BOLD='\033[1m'
    _DIM='\033[2m'
    _GREEN='\033[0;32m'
    _YELLOW='\033[0;33m'
    _CYAN='\033[0;36m'
    _RED='\033[0;31m'
    _RESET='\033[0m'
else
    # shellcheck disable=SC2034 # used by the handlers
    _BOLD="" _DIM="" _GREEN="" _YELLOW="" _CYAN="" _RED="" _RESET=""
fi

_info()    { printf '%b\n' "${_CYAN}::${_RESET} $1"; }
_success() { printf '%b\n' "${_GREEN}✓${_RESET} $1"; }
_warn()    { printf '%b\n' "${_YELLOW}!${_RESET} $1" >&2; }
_error()   { printf '%b\n' "${_RED}✗${_RESET} $1" >&2; }

# Record one change for the summary of the dot run that started this handler.
note_change() {
    [[ -n "${DOT_CHANGES_FILE:-}" ]] || return 0
    printf '%s\n' "$1" >>"$DOT_CHANGES_FILE"
}

BACKUP_DIR="${BACKUP_DIR:-$HOME/dotfiles_backup}"

# True when $1 is a symlink whose text, or resolved target, is inside the
# dotfiles checkout.
is_dotfiles_link() {
    [[ -L "$1" ]] || return 1
    local raw real resolved
    raw="$(readlink "$1")" || return 1
    real="$(cd -P "$DOTFILES_DIR" 2>/dev/null && pwd)" || real="$DOTFILES_DIR"
    case "$raw" in
        "$DOTFILES_DIR"/* | "$real"/*) return 0 ;;
    esac
    resolved="$(cd -P "$(dirname "$1")" 2>/dev/null && cd -P "$(dirname "$raw")" 2>/dev/null && pwd)" || return 1
    case "$resolved/" in
        "$real"/*) return 0 ;;
    esac
    return 1
}

# Copy $1 into $BACKUP_DIR before it is replaced. Links into the repo hold
# nothing to keep. An earlier backup is never overwritten.
backup_item() {
    local src="$1" relative dest suffix="" n=0 out
    [[ -e "$src" || -L "$src" ]] || return 0
    is_dotfiles_link "$src" && return 0
    relative="${src#"$HOME"/}"
    dest="$BACKUP_DIR/$relative"
    [[ -L "$src" && ! -e "$src" ]] && suffix=".broken-link-target"
    out="$dest$suffix"
    while [[ -e "$out" || -L "$out" ]]; do
        n=$((n + 1))
        out="$dest.$n$suffix"
    done
    mkdir -p "$(dirname "$dest")"
    if [[ -n "$suffix" ]]; then
        readlink "$src" >"$out" 2>/dev/null || true
        _info "Noted broken link ${_DIM}$relative${_RESET}"
    else
        cp -RL "$src" "$out"
        _info "Backed up ${_DIM}$relative${_RESET}"
    fi
}

# Link $2 to $1, backing up whatever was there first.
link_file() {
    if [[ -L "$2" && "$2" -ef "$1" ]]; then
        return 0
    fi
    backup_item "$2"
    ln -snf "$1" "$2"
    _success "Linked ${_DIM}${2#"$HOME"/}${_RESET}"
    note_change "linked ~/${2#"$HOME"/}"
}

# ln -snf without a backup, skipped when the link is already right. Returns 0
# only when it changed the link.
ensure_link() {
    if [[ -L "$2" && "$2" -ef "$1" ]]; then
        return 1
    fi
    ln -snf "$1" "$2"
    note_change "linked ~/${2#"$HOME"/}"
}

# Link $2.service and $2.timer from the repo folder $1 into the user's systemd
# units and enable the timer. Without a user session (ssh-only box, container)
# the links are still made and enabling is left for a later run.
install_user_timer() {
    local src_dir="$DOTFILES_DIR/$1" timer="$2.timer" unit
    local dest_dir="$HOME/.config/systemd/user"

    if ! command -v systemctl &>/dev/null; then
        _warn "systemctl not found; skipping $timer"
        return 0
    fi
    mkdir -p "$dest_dir"
    for unit in "$2.service" "$timer"; do
        if [[ ! -f "$src_dir/$unit" ]]; then
            _warn "unit not found: $src_dir/$unit"
            return 1
        fi
        link_file "$src_dir/$unit" "$dest_dir/$unit"
    done
    if ! systemctl --user daemon-reload 2>/dev/null; then
        _warn "No systemd user session; $timer linked but not enabled"
        return 0
    fi
    systemctl --user is-enabled --quiet "$timer" 2>/dev/null &&
        systemctl --user is-active --quiet "$timer" && return 0
    systemctl --user enable --now "$timer" || return 1
    _success "Enabled $timer"
    note_change "enabled $timer"
}

# 1Password can serve secrets: a service-account token op accepts, or a
# reachable desktop app. Prints why not.
op_ready() {
    if ! command -v op >/dev/null 2>&1; then
        _warn "1Password CLI not installed"
        return 1
    fi
    local token_file="${OP_SERVICE_ACCOUNT_TOKEN_FILE:-$HOME/.config/op/service-account-token}"
    if [[ -z "${OP_SERVICE_ACCOUNT_TOKEN:-}" && -r "$token_file" ]]; then
        OP_SERVICE_ACCOUNT_TOKEN="$(<"$token_file")"
        [[ -n "$OP_SERVICE_ACCOUNT_TOKEN" ]] && export OP_SERVICE_ACCOUNT_TOKEN
    fi
    if [[ -n "${OP_SERVICE_ACCOUNT_TOKEN:-}" ]]; then
        op user get --me >/dev/null 2>&1 && return 0
        _error "1Password rejected the service account token in $token_file"
        return 1
    fi
    local out
    if ! out="$(op account list 2>&1)"; then
        _error "1Password CLI cannot connect to the desktop app"
        case "$out" in
            *"cannot connect to 1Password app"*)
                _info "Fix: 1Password app > Settings > Developer > Enable 'Connect with 1Password CLI'"
                ;;
        esac
        return 1
    fi
}
