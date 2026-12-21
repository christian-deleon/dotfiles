#!/bin/bash
# Install QMD, the search engine behind `dot recall`, into ~/.local/share/qmd.
# Its own prefix rather than `npm install -g`: with node from mise the global prefix
# belongs to one node version and is lost with it.
#
# Pinned because dot recall uses QMD's library and reads its embed output. To upgrade, change
# the version, run this with --force, and check `dot recall refresh` and a search.
set -eo pipefail

version=2.9.0
prefix="${XDG_DATA_HOME:-$HOME/.local/share}/qmd"
bin_dir="$HOME/.local/bin"

if [[ "${1:-}" != --force ]] && command -v qmd &>/dev/null; then
    echo "qmd is already installed"
    exit 0
fi
if ! command -v npm &>/dev/null; then
    echo "qmd needs npm and Node.js 22 or later" >&2
    exit 1
fi

mkdir -p "$prefix" "$bin_dir"
npm install --prefix "$prefix" --no-fund --no-audit "@tobilu/qmd@$version"
ln -snf "$prefix/node_modules/.bin/qmd" "$bin_dir/qmd"
echo "Installed qmd $version to $bin_dir/qmd"
