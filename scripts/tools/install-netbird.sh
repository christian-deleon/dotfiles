#!/bin/bash
# Install the NetBird client with NetBird's own installer, which adds its apt or
# yum repository, installs the package and registers the daemon. Used only where
# the manifest has no package for the host (Amazon Linux).
# https://docs.netbird.io/get-started/install/linux
set -eo pipefail

if [[ "${1:-}" != --force ]] && command -v netbird &>/dev/null; then
    echo "netbird is already installed"
    exit 0
fi

installer="$(mktemp)"
trap 'rm -f -- "$installer"' EXIT
curl -fsSL -o "$installer" https://pkgs.netbird.io/install.sh
SKIP_UI_APP=true sh "$installer"
