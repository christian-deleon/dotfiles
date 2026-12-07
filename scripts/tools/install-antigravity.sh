#!/bin/bash
# Install the Antigravity CLI (agy) into ~/.local/bin.
# Same release manifest and SHA-512 check as https://antigravity.google/cli/install.sh,
# minus its final `agy install`, which appends PATH lines to shell rc files that
# .commonrc already covers. agy updates itself in the background afterwards.
set -eo pipefail

bin_dir="$HOME/.local/bin"
dest="$bin_dir/agy"
base_url="https://antigravity-cli-auto-updater-974169037036.us-central1.run.app"

if [[ "${1:-}" != --force ]] && { command -v agy &>/dev/null || [[ -x "$dest" ]]; }; then
    echo "agy is already installed"
    exit 0
fi

case "$(uname -s)" in
    Darwin) os=darwin ;;
    Linux) os=linux ;;
    *) echo "Unsupported OS: $(uname -s)" >&2; exit 1 ;;
esac
case "$(uname -m)" in
    x86_64 | amd64) arch=amd64 ;;
    arm64 | aarch64) arch=arm64 ;;
    *) echo "Unsupported architecture: $(uname -m)" >&2; exit 1 ;;
esac
platform="${os}_${arch}"
if [[ $os == linux ]] && ldd /bin/ls 2>&1 | grep -q musl; then
    platform+=_musl
fi

work="$(mktemp -d)"
trap 'rm -rf -- "$work"' EXIT

manifest="$(curl -fsSL "$base_url/manifests/$platform.json")"
url="$(jq -r '.url // empty' <<<"$manifest")"
sha512="$(jq -r '.sha512 // empty' <<<"$manifest")"
if [[ -z "$url" || -z "$sha512" ]]; then
    echo "Could not read the agy release manifest for $platform" >&2
    exit 1
fi

curl -fsSL -o "$work/payload" "$url"
if [[ $os == darwin ]]; then
    actual="$(shasum -a 512 "$work/payload" | cut -d' ' -f1)"
else
    actual="$(sha512sum "$work/payload" | cut -d' ' -f1)"
fi
if [[ "$actual" != "$sha512" ]]; then
    echo "agy download does not match the manifest checksum — not installing" >&2
    exit 1
fi

case "$url" in
    *.tar.gz*)
        tar -xzf "$work/payload" -C "$work" antigravity
        mv -- "$work/antigravity" "$work/agy"
        ;;
    *) mv -- "$work/payload" "$work/agy" ;;
esac

mkdir -p "$bin_dir"
chmod 755 "$work/agy"
mv -f -- "$work/agy" "$dest"
[[ $os == darwin ]] && xattr -d com.apple.quarantine "$dest" 2>/dev/null || true
echo "Installed agy $(jq -r '.version // empty' <<<"$manifest") to $dest"
