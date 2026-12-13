# summary: Global npm packages
# requires: npm

# A version manager such as mise or nvm puts its own npm first on PATH, with globals per node
# version that it installs itself. Global CLIs live under Homebrew's node, when there is one.
npm_() {
    local brewed=""
    command -v brew > /dev/null && brewed="$(brew --prefix)/bin/npm"
    if [[ -x "$brewed" ]]; then "$brewed" "$@"; else npm "$@"; fi
}

list() {
    npm_ ls -g --depth=0 --parseable 2>/dev/null \
        | tail -n +2 \
        | sed 's|.*/node_modules/||' \
        | grep -v '^npm$' || true
}

install() {
    npm_ install -g "$@"
}
