# Category: dot CLI completions

# internal: source dot's completion script, cached by dot self update; generate it when missing
function _comp_dot_load() {
    local cache="${XDG_CACHE_HOME:-$HOME/.cache}/dotfiles/dot-completion.bash"
    if [[ ! -s $cache ]] && command -v dot >/dev/null 2>&1; then
        mkdir -p "${cache%/*}"
        if command dot self completion >"$cache.tmp" 2>/dev/null; then
            mv -f "$cache.tmp" "$cache"
        else
            rm -f "$cache.tmp"
        fi
    fi
    # shellcheck source=/dev/null
    [[ -s $cache ]] && source "$cache"
}
_comp_dot_load
