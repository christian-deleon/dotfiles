#!/bin/bash
# Pods handler — referenced from manifest.yaml.
# Sourced by scripts/lib.sh. Uses helpers: _info, _success, _warn.
#
# Pods' auto connect and its away-from-ear battery read BLE adverts through
# BlueZ's advertisement monitor, which only exists with Experimental = true.
# main.conf is a pacman backup file, so the edit survives bluez upgrades.

install_pods_config() {
    local conf=/etc/bluetooth/main.conf

    if [[ ! -f $conf ]]; then
        _info "No $conf; skipping BlueZ experimental mode for Pods"
        return 0
    fi
    if sed -n '/^\[General\]/,/^\[/p' "$conf" | grep -Eq '^Experimental[[:space:]]*=[[:space:]]*true[[:space:]]*$'; then
        return 0
    fi

    if sed -n '/^\[General\]/,/^\[/p' "$conf" | grep -Eq '^#?Experimental[[:space:]]*='; then
        sudo sed -i '/^\[General\]/,/^\[/ s/^#\{0,1\}Experimental[[:space:]]*=.*/Experimental = true/' "$conf" || return 1
    else
        sudo sed -i '/^\[General\]/a Experimental = true' "$conf" || return 1
    fi
    # Restarting drops connected Bluetooth devices, so only on a real change.
    sudo systemctl try-restart bluetooth.service || _warn "Could not restart bluetooth.service; reboot to apply"
    note_change "BlueZ experimental mode on (Pods auto connect)"
    _success "Enabled BlueZ experimental mode for Pods"
}
