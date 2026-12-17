#!/bin/bash
# Hyprland / Omarchy overlay handlers — referenced from manifest.yaml.
# Run by scripts/handler-run.sh and sourced by the post-update hook. No set -e here.
#
# ~/.config/hypr and ~/.config/omarchy stay real directories Omarchy owns.
# This repo only copies personal overlays into them (never directory-stows).

desktop_dotfiles_dir() {
    if [[ -n ${DOTFILES_DIR:-} ]]; then
        printf '%s\n' "$DOTFILES_DIR"
        return 0
    fi
    local here
    here="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
    printf '%s\n' "$here"
}

desktop_omarchy_path() {
    if [[ -n ${OMARCHY_PATH:-} && -d ${OMARCHY_PATH}/config ]]; then
        printf '%s\n' "$OMARCHY_PATH"
        return 0
    fi
    if [[ -d /usr/share/omarchy/config ]]; then
        printf '%s\n' /usr/share/omarchy
        return 0
    fi
    if [[ -d ${HOME}/.local/share/omarchy/config ]]; then
        printf '%s\n' "$HOME/.local/share/omarchy"
        return 0
    fi
    return 1
}

_desktop_log() {
    local fn=$1
    shift
    if declare -F "$fn" >/dev/null; then
        "$fn" "$@"
    else
        printf '%s\n' "$*"
    fi
}

desktop_install_file() {
    local src=$1 dest=$2
    [[ -f $src ]] || return 1
    mkdir -p "$(dirname "$dest")"
    if [[ -f $dest ]] && cmp -s -- "$src" "$dest"; then
        return 0
    fi
    cp -a -- "$src" "$dest"
}

# Copy packaged user templates into dest without overwriting anything already there.
desktop_seed_stock_tree() {
    local dest=$1 rel=$2
    local src
    src="$(desktop_omarchy_path)/config/${rel}"
    [[ -d $src ]] || return 0
    mkdir -p "$dest"
    cp -an -- "$src"/. "$dest"/
}

# If dest is a symlink into this repo, replace it with a real directory
# seeded from the Omarchy package. Existing real directories are left in place
# and only missing stock files are added.
desktop_ensure_real_dir() {
    local dest=$1
    local rel=$2
    local target tmp

    if [[ -L $dest ]]; then
        target="$(readlink -f -- "$dest" || true)"
        case "$target" in
            "$(desktop_dotfiles_dir)"/*) ;;
            *)
                _desktop_log _warn "Refusing to replace $dest (symlink to ${target:-unknown})"
                return 1
                ;;
        esac
        tmp="$(mktemp -d "${dest}.migrating.XXXXXX")"
        desktop_seed_stock_tree "$tmp" "$rel"
        rm -f -- "$dest"
        mv -- "$tmp" "$dest"
        _desktop_log _info "Replaced stow symlink $dest with a real directory"
        return 0
    fi

    mkdir -p "$dest"
    desktop_seed_stock_tree "$dest" "$rel"
}

# Omarchy treats shell.json as authoritative (no defaults merged back in), so
# overlay only our keys instead of replacing the file. Plugin entries merge by
# id and only into plugins already enabled: adding one would enable a plugin
# that may not be installed on this machine.
desktop_apply_shell_overlay() {
    local dest=$1/shell.json overlay=$2
    [[ -f $dest && -f $overlay ]] || return 0
    python3 - "$dest" "$overlay" <<'PY'
import json
import sys
from pathlib import Path

path = Path(sys.argv[1])
try:
    data = json.loads(path.read_text())
    overlay = json.loads(Path(sys.argv[2]).read_text())
except (OSError, ValueError) as err:
    print(f"shell overlay skipped: {err}", file=sys.stderr)
    sys.exit(0)

def merge(base, over):
    for key, value in over.items():
        current = base.get(key)
        if key == "plugins" and isinstance(value, list) and isinstance(current, list):
            by_id = {e.get("id"): e for e in current if isinstance(e, dict)}
            for entry in value:
                if isinstance(entry, dict) and entry.get("id") in by_id:
                    by_id[entry["id"]].update(entry)
        elif isinstance(value, dict) and isinstance(current, dict):
            merge(current, value)
        else:
            base[key] = value

before = json.dumps(data, sort_keys=True)
merge(data, overlay)
if json.dumps(data, sort_keys=True) != before:
    path.write_text(json.dumps(data, indent=2) + "\n")
PY
}

desktop_ensure_dropbox_widget() {
    local dest=$1/shell.json
    [[ -f $dest ]] || return 0
    python3 - "$dest" <<'PY'
import json
import sys
from pathlib import Path

path = Path(sys.argv[1])
try:
    data = json.loads(path.read_text())
except (OSError, ValueError):
    sys.exit(0)

right = data.setdefault("bar", {}).setdefault("layout", {}).setdefault("right", [])
ids = [item.get("id") for item in right if isinstance(item, dict)]
if "omarchy.dropbox" in ids:
    sys.exit(0)

widget = {"id": "omarchy.dropbox"}
if "omarchy.tray" in ids:
    right.insert(ids.index("omarchy.tray") + 1, widget)
else:
    right.insert(0, widget)
path.write_text(json.dumps(data, indent=2) + "\n")
PY
}

apply_hypr_overlays() {
    local repo dest src
    repo="$(desktop_dotfiles_dir)"
    dest="${XDG_CONFIG_HOME:-$HOME/.config}/hypr"

    desktop_ensure_real_dir "$dest" hypr || return 1

    for src in "$repo"/hypr/overlays/*.lua; do
        [[ -f $src ]] || continue
        desktop_install_file "$src" "$dest/$(basename "$src")"
    done

    for src in "$repo"/hypr/scripts/*.sh; do
        [[ -f $src ]] || continue
        case "$(basename "$src")" in
            lid-handler.sh | lock-session.sh) continue ;;
        esac
        desktop_install_file "$src" "$dest/$(basename "$src")"
        chmod +x -- "$dest/$(basename "$src")"
    done

    _desktop_log _success "Applied Hyprland overlays"
}

apply_omarchy_overlays() {
    local repo dest name src
    repo="$(desktop_dotfiles_dir)"
    dest="${XDG_CONFIG_HOME:-$HOME/.config}/omarchy"

    desktop_ensure_real_dir "$dest" omarchy || return 1

    if [[ -d $repo/omarchy/.config/omarchy/branding ]]; then
        mkdir -p "$dest/branding"
        for src in "$repo"/omarchy/.config/omarchy/branding/*; do
            [[ -f $src ]] || continue
            desktop_install_file "$src" "$dest/branding/$(basename "$src")"
        done
    fi

    mkdir -p "$dest/themes"
    if [[ -d $repo/omarchy/.config/omarchy/themes ]]; then
        for src in "$repo"/omarchy/.config/omarchy/themes/*/; do
            [[ -d $src ]] || continue
            name="$(basename "$src")"
            ln -snf -- "${src%/}" "$dest/themes/$name"
        done
    fi

    if [[ -d $repo/omarchy/.config/omarchy/extensions ]]; then
        mkdir -p "$dest/extensions"
        for src in "$repo"/omarchy/.config/omarchy/extensions/*; do
            [[ -f $src ]] || continue
            desktop_install_file "$src" "$dest/extensions/$(basename "$src")"
        done
    fi

    src="$repo/omarchy/hooks/post-update.d/reapply-desktop-overlays"
    if [[ -f $src ]]; then
        mkdir -p "$dest/hooks/post-update.d"
        desktop_install_file "$src" "$dest/hooks/post-update.d/reapply-desktop-overlays"
        chmod +x -- "$dest/hooks/post-update.d/reapply-desktop-overlays"
    fi

    desktop_apply_shell_overlay "$dest" "$repo/omarchy/shell.overlay.json"
    desktop_ensure_dropbox_widget "$dest"

    for src in "$repo"/omarchy/systemd/*.service.d/*.conf; do
        [[ -f $src ]] || continue
        desktop_install_file "$src" \
            "${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/$(basename "$(dirname "$src")")/$(basename "$src")"
    done

    _desktop_log _success "Applied Omarchy overlays"
}

install_hypr_config() {
    apply_hypr_overlays
}

install_omarchy_config() {
    apply_omarchy_overlays
}
