#!/bin/bash
# Install the Topsoil CLI into ~/.local/bin from a GitHub release tarball.
# Later upgrades belong to `topsoil upgrade`; this script skips when the
# binary is already present unless --force is given.
# The release repo is private: set TOPSOIL_RELEASE_REPO in the environment
# or in untracked ~/.localrc. Never hardcode it in this public repo.
set -eo pipefail

bin_dir="$HOME/.local/bin"
dest="$bin_dir/topsoil"

if [[ "${1:-}" != --force ]] && { command -v topsoil &>/dev/null || [[ -x "$dest" ]]; }; then
    echo "topsoil is already installed"
    exit 0
fi

repo="${TOPSOIL_RELEASE_REPO:-}"
if [[ -z "$repo" && -f "$HOME/.localrc" ]]; then
    repo="$(
        awk '
            /^[[:space:]]*(export[[:space:]]+)?TOPSOIL_RELEASE_REPO=/ {
                sub(/^[^=]*=/, "")
                gsub(/^["'\'']|["'\'']$/, "")
                val = $0
            }
            END { if (val != "") print val }
        ' "$HOME/.localrc"
    )"
fi
if [[ -z "$repo" ]]; then
    echo "Set TOPSOIL_RELEASE_REPO in ~/.localrc to the GitHub owner/repo that publishes Topsoil releases." >&2
    exit 1
fi

if ! command -v gh &>/dev/null; then
    echo "gh is required to download Topsoil. Install and authenticate gh, or install the release tarball by hand." >&2
    exit 1
fi

case "$(uname -s)" in
    Darwin) os=darwin ;;
    Linux) os=linux ;;
    *) echo "Unsupported OS: $(uname -s)" >&2; exit 1 ;;
esac
case "$(uname -m)" in
    x86_64 | amd64) arch=x64 ;;
    arm64 | aarch64) arch=arm64 ;;
    *) echo "Unsupported architecture: $(uname -m)" >&2; exit 1 ;;
esac

tag="$(gh release view -R "$repo" --json tagName -q .tagName)"
version="${tag#v}"
asset="topsoil-${version}-${os}-${arch}.tar.gz"

work="$(mktemp -d)"
trap 'rm -rf -- "$work"' EXIT

gh release download "$tag" -R "$repo" -D "$work" -p "$asset" -p SHA256SUMS

if [[ $os == darwin ]]; then
    actual="$(shasum -a 256 "$work/$asset" | cut -d' ' -f1)"
else
    actual="$(sha256sum "$work/$asset" | cut -d' ' -f1)"
fi
expected="$(awk -v f="$asset" '$2 == f || $2 == "*"f { print $1; exit }' "$work/SHA256SUMS")"
if [[ -z "$expected" || "$actual" != "$expected" ]]; then
    echo "Topsoil download does not match SHA256SUMS — not installing" >&2
    exit 1
fi

tar -xzf "$work/$asset" -C "$work"
payload="$work/topsoil-${version}-${os}-${arch}/topsoil"
if [[ ! -f "$payload" ]]; then
    echo "Topsoil tarball did not contain the topsoil binary" >&2
    exit 1
fi

mkdir -p "$bin_dir"
chmod 755 "$payload"
mv -f -- "$payload" "$dest"
[[ $os == darwin ]] && xattr -d com.apple.quarantine "$dest" 2>/dev/null || true
echo "Installed topsoil $version to $dest"
