# summary: Global npm packages
# requires: npm

installed() {
    npm ls -g --depth=0 --parseable 2>/dev/null \
        | tail -n +2 \
        | sed 's|.*/node_modules/||' \
        | grep -v '^npm$' \
        | sort || true
}

capture() {
    step "Recording global npm packages"
    installed > "$SRC/$LISTS/npm-global.txt"
    entries "$LISTS/npm-global.txt"
}

restore() {
    local list="$SRC/$LISTS/npm-global.txt" packages=()
    [[ -f "$list" ]] || return 0
    step "Installing global npm packages"
    mapfile -t packages < <(comm -13 <(installed) <(sort "$list"))
    if (( ${#packages[@]} )); then
        npm install -g "${packages[@]}"
    fi
    show "${#packages[@]}" "npm packages installed"
}
