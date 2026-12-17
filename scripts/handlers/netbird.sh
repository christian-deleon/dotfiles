#!/bin/bash
# NetBird handler — referenced from manifest.yaml.
# Run by scripts/handler-run.sh. Uses helpers from scripts/handler-lib.sh: _info, _success, _warn, note_change.
#
# Arch's netbird-bin ships the netbird@.service template, whose socket is
# /run/netbird/<instance>.sock. The instance is `main` because netbird-ui-bin's
# desktop entry connects to main.sock; the CLI finds a lone socket there on its
# own. Moving the socket back to /run/netbird.sock breaks the tray app.
# Other packages ship no unit, so the daemon is registered with
# `netbird service install`, as NetBird's own installer does.

install_netbird_service() {
    if [[ -f /usr/lib/systemd/system/netbird@.service ]]; then
        _netbird_template_unit
    elif [[ $OSTYPE == darwin* ]]; then
        _netbird_cli_service /Library/LaunchDaemons/netbird.plist
    elif command -v systemctl &>/dev/null; then
        _netbird_cli_service /etc/systemd/system/netbird.service
    else
        _info "systemctl not found; skipping the NetBird service"
    fi
}

_netbird_template_unit() {
    local unit=netbird@main.service other

    # Two daemons would fight over the wt0 interface.
    if [[ -e /etc/systemd/system/netbird.service ]]; then
        _warn "netbird.service from NetBird's install script is still there; remove it first: sudo netbird service stop && sudo netbird service uninstall"
        return 1
    fi
    other=$(systemctl list-units --plain --no-legend --state=active 'netbird@*.service' |
        awk -v main="$unit" '$1 != main { print $1 }')
    if [[ -n $other ]]; then
        _warn "$other is running; netbird-ui-bin's launcher expects $unit. Switch: sudo systemctl disable --now $other && sudo systemctl enable --now $unit"
        return 1
    fi

    if ! systemctl is-enabled --quiet "$unit" || ! systemctl is-active --quiet "$unit"; then
        sudo systemctl enable --now "$unit" || return 1
        note_change "enabled and started $unit"
    fi
    _success "NetBird service running ($unit)"
}

# $1: the unit or launchd plist that `netbird service install` writes.
_netbird_cli_service() {
    local unit_file=$1

    if [[ ! -e $unit_file ]]; then
        sudo netbird service install || return 1
        sudo netbird service start || return 1
        note_change "installed and started the NetBird service"
    fi
    _success "NetBird service installed"
}
