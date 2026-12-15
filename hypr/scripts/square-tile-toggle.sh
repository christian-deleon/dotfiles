#!/usr/bin/env bash
# Square the focused window on its monitor, or restore it. No Hyprland reload.
set -Eeuo pipefail

readonly TAG=square

die() {
    printf '%s: %s\n' "${0##*/}" "$*" >&2
    exit 1
}

hypr_dispatch() {
    local lua=$1
    shift
    hyprctl dispatch "$lua" >/dev/null 2>&1 || hyprctl dispatch "$@" >/dev/null
}

gaps_out() {
    local raw
    raw=$(hyprctl getoption general:gaps_out 2>/dev/null || true)
    if [[ $raw =~ ([0-9]+) ]]; then
        printf '%s\n' "${BASH_REMATCH[1]}"
    else
        printf '3\n'
    fi
}

# Omarchy's hyprbars titlebar sits above a floating window, outside the box
# Hyprland centers. hyprctl can't tell which windows opt out of it, so budget
# for it on every window, as Omarchy's own floating placement does.
titlebar_height() {
    local enabled height
    enabled=$(hyprctl getoption -j plugin:hyprbars:enabled 2>/dev/null | jq -r '.bool' 2>/dev/null) || true
    height=$(hyprctl getoption -j plugin:hyprbars:bar_height 2>/dev/null | jq -r '.int' 2>/dev/null) || true
    if [[ $enabled == true && $height =~ ^[0-9]+$ ]]; then
        printf '%s\n' "$height"
    else
        printf '0\n'
    fi
}

main() {
    local win addr window floating pinned fullscreen mon_id mon
    local area_x area_y usable_w usable_h gaps titlebar avail_h side x y

    win=$(hyprctl activewindow -j) || die "hyprctl activewindow failed"
    addr=$(jq -r '.address // empty' <<<"$win")
    [[ -n $addr && $addr != null ]] || exit 0
    window="address:$addr"
    floating=$(jq -r '.floating' <<<"$win")
    pinned=$(jq -r '.pinned' <<<"$win")
    fullscreen=$(jq -r '.fullscreen' <<<"$win")

    if jq -e --arg t "$TAG" '.tags | index($t) != null' <<<"$win" >/dev/null; then
        hypr_dispatch "hl.dsp.window.tag({ window = \"$window\", tag = \"-$TAG\" })" tagwindow "-$TAG" "$window"
        if [[ $pinned == true ]]; then
            hypr_dispatch "hl.dsp.window.pin({ window = \"$window\", action = \"off\" })" pin "$window"
        fi
        if [[ $floating == true ]]; then
            hypr_dispatch "hl.dsp.window.float({ window = \"$window\", action = \"off\" })" togglefloating "$window"
        fi
        return 0
    fi

    mon_id=$(jq -r '.monitor' <<<"$win")
    mon=$(hyprctl monitors -j | jq --argjson id "$mon_id" '.[] | select(.id == $id)')
    [[ -n $mon ]] || die "monitor ${mon_id} not found"

    # reserved is [left, top, right, bottom] in logical pixels; width and
    # height are the unrotated mode in physical pixels.
    IFS=$'\t' read -r area_x area_y usable_w usable_h < <(jq -r '
        (if .transform % 2 == 1 then [.height, .width] else [.width, .height] end) as [$w, $h]
        | [.x + .reserved[0], .y + .reserved[1],
           ($w / .scale | floor) - .reserved[0] - .reserved[2],
           ($h / .scale | floor) - .reserved[1] - .reserved[3]]
        | map(floor) | @tsv' <<<"$mon")
    gaps=$(gaps_out)
    titlebar=$(titlebar_height)
    avail_h=$((usable_h - titlebar))
    if ((usable_w < avail_h)); then
        side=$usable_w
    else
        side=$avail_h
    fi
    side=$((side - 2 * gaps))
    if ((side < 200)); then
        side=200
    fi
    x=$((area_x + (usable_w - side) / 2))
    y=$((area_y + titlebar + (avail_h - side) / 2))

    if [[ $fullscreen != 0 && $fullscreen != false ]]; then
        hypr_dispatch "hl.dsp.window.fullscreen({ window = \"$window\", action = \"unset\" })" fullscreenstate 0 "$window"
    fi
    if [[ $pinned == true ]]; then
        hypr_dispatch "hl.dsp.window.pin({ window = \"$window\", action = \"off\" })" pin "$window"
    fi
    if [[ $floating != true ]]; then
        hypr_dispatch "hl.dsp.window.float({ window = \"$window\", action = \"on\" })" togglefloating "$window"
    fi
    hypr_dispatch "hl.dsp.window.resize({ window = \"$window\", x = $side, y = $side })" resizeactive exact "$side" "$side" "$window"
    hypr_dispatch "hl.dsp.window.move({ window = \"$window\", x = $x, y = $y, relative = false })" movewindowpixel exact "$x" "$y,$window"
    hypr_dispatch "hl.dsp.window.tag({ window = \"$window\", tag = \"+$TAG\" })" tagwindow "+$TAG" "$window"
}

main "$@"
