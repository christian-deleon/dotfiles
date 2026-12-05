#!/bin/bash
# Gitea handler — referenced from manifest.yaml (gitea-cli config).
# Sourced by scripts/lib.sh. Uses helpers: _info, _success, _warn.

GITEA_OP_ITEM="op://oemsd2j65rk7difjj4ch2jgblu/3wscshj4ordtqjwjyeko2impvm"

# Logs gt in to the personal Gitea from the same 1Password item the MCP
# server uses. An existing login is kept: after rotating the token, run
# `gt auth logout --host <host>` and then `dot install gitea-cli`.
install_gitea_cli_login() {
    if ! command -v gt &>/dev/null; then
        _warn "gt not installed — skipping Gitea login"
        return 0
    fi
    if ! command -v op &>/dev/null; then
        _warn "1Password CLI not installed — skipping Gitea login"
        return 0
    fi
    if ! op_ready; then
        _warn "1Password is not available — skipping Gitea login"
        return 0
    fi

    local url token
    url="$(op read "$GITEA_OP_ITEM/hostname" 2>/dev/null)"
    token="$(op read "$GITEA_OP_ITEM/credential" 2>/dev/null)"
    if [[ -z "$url" || -z "$token" ]]; then
        _warn "Could not read the Gitea item from 1Password — skipping gt login"
        return 0
    fi

    if gt auth status --host "$url" --json user 2>/dev/null | grep -q '"user"'; then
        _info "gt login for $url already present"
        return 0
    fi

    if printf '%s\n' "$token" | gt auth login --host "$url" --with-token --no-input >/dev/null 2>&1 \
        || printf '%s\n' "$token" | gt auth login --host "$url" --with-token --no-input --credential-store file >/dev/null 2>&1; then
        _success "Logged gt in to $url"
    else
        _warn "gt auth login failed — is Netbird connected? Reconnect it and run: dot install gitea-cli"
    fi
}
