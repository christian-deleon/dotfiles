#!/bin/bash
# Install Grok Build TUI (unified 2.0+ build) via the official installer
# https://x.ai/cli/unified/install.sh
set -eo pipefail

if [[ "${1:-}" != --force ]] && command -v grok &>/dev/null; then
    version_out="$(grok --version 2>/dev/null || true)"
    if [[ "$version_out" == *"[unified]"* ]]; then
        echo "grok is already installed"
        exit 0
    fi
fi

mkdir -p "$HOME/.local/bin"
installer="$(mktemp)"
trap 'rm -f -- "$installer"' EXIT
curl -fsSL -o "$installer" https://x.ai/cli/unified/install.sh
bash "$installer"
