#!/bin/bash
# Pods handler — referenced from manifest.yaml.
# Run by scripts/handler-run.sh. Uses helpers from scripts/handler-lib.sh: _info, _success, _warn.
#
# Pods' auto connect and its away-from-ear battery read BLE adverts through
# BlueZ's advertisement monitor, which only exists with Experimental = true.
# main.conf is a pacman backup file, so the edit survives bluez upgrades.

install_pods_config() {
    install_pods_dock_mic_hook
    install_pods_bluez_experimental
}

# Pods makes its AirPods mic the default input on every connect; this
# WirePlumber hook keeps the desk mic as default whenever it is plugged in.
install_pods_dock_mic_hook() {
    local src="$DOTFILES_DIR/pods/wireplumber"
    local conf_dir="${XDG_CONFIG_HOME:-$HOME/.config}/wireplumber/wireplumber.conf.d"
    local script_dir="${XDG_DATA_HOME:-$HOME/.local/share}/wireplumber/scripts"
    local changed=false

    mkdir -p "$conf_dir" "$script_dir"
    ensure_link "$src/90-prefer-dock-mic.conf" "$conf_dir/90-prefer-dock-mic.conf" && changed=true
    ensure_link "$src/90-prefer-dock-mic.lua" "$script_dir/90-prefer-dock-mic.lua" && changed=true

    if $changed; then
        systemctl --user try-restart wireplumber.service 2>/dev/null \
            || _warn "Could not restart WirePlumber; log out and back in to apply"
        _success "Linked the desk mic preference for WirePlumber"
    fi
}

install_pods_bluez_experimental() {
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
