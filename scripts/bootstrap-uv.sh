# shellcheck shell=bash
# ensure_uv: put uv on PATH, downloading the latest release into ~/.local/bin
# when it is missing. Sourced by install.sh and bin/dot, so it must run under
# macOS's bash 3.2 with nothing but curl, tar and a sha256 tool installed.

_uv_target() {
    local os arch
    os=$(uname -s)
    arch=$(uname -m)
    case $arch in
        arm64) arch=aarch64 ;;
        amd64) arch=x86_64 ;;
    esac
    case $os in
        Linux) printf '%s-unknown-linux-musl\n' "$arch" ;;
        Darwin) printf '%s-apple-darwin\n' "$arch" ;;
        *) return 1 ;;
    esac
}

_uv_sha256() {
    if command -v sha256sum >/dev/null 2>&1; then
        sha256sum "$1" | awk '{print $1}'
    else
        shasum -a 256 "$1" | awk '{print $1}'
    fi
}

ensure_uv() {
    local bin_dir=${DOTFILES_BIN_DIR:-$HOME/.local/bin}
    case ":$PATH:" in
        *":$bin_dir:"*) ;;
        *) PATH=$bin_dir:$PATH ;;
    esac
    command -v uv >/dev/null 2>&1 && return 0

    local target asset url tmp want got
    target=$(_uv_target) || {
        echo "dot: no uv release for $(uname -s) $(uname -m); install uv and retry" >&2
        return 1
    }
    asset="uv-$target.tar.gz"
    url="https://github.com/astral-sh/uv/releases/latest/download/$asset"
    tmp=$(mktemp -d "${TMPDIR:-/tmp}/dot-uv.XXXXXX") || return 1

    echo "Installing uv ($target) into $bin_dir..." >&2
    if ! curl -fsSL -o "$tmp/$asset" "$url" || ! curl -fsSL -o "$tmp/$asset.sha256" "$url.sha256"; then
        echo "dot: could not download $url" >&2
        rm -rf "$tmp"
        return 1
    fi
    want=$(awk '{print $1}' "$tmp/$asset.sha256")
    got=$(_uv_sha256 "$tmp/$asset")
    if [ -z "$want" ] || [ "$want" != "$got" ]; then
        echo "dot: checksum mismatch for $asset; not installing it" >&2
        rm -rf "$tmp"
        return 1
    fi
    tar -xzf "$tmp/$asset" -C "$tmp" && mkdir -p "$bin_dir" &&
        cp "$tmp/uv-$target/uv" "$tmp/uv-$target/uvx" "$bin_dir/" &&
        chmod 755 "$bin_dir/uv" "$bin_dir/uvx"
    local rc=$?
    rm -rf "$tmp"
    return $rc
}
