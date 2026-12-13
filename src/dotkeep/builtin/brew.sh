# summary: Brewfile from Homebrew: taps, formulae and casks
# requires: brew
# lists: Brewfile

# Only Homebrew's own kinds. App Store apps, editor extensions, npm, uv, cargo and go tools have
# their own plugins, and the dump would read whichever of those tools is first on PATH.
capture() {
    step "Refreshing Brewfile"
    HOMEBREW_NO_AUTO_UPDATE=1 brew bundle dump --force --tap --formula --cask \
        --file="$SRC/$LISTS/Brewfile" > /dev/null 2>&1
    entries "$LISTS/Brewfile"
}

# --no-upgrade, so a restore installs only what is missing. A Brewfile from a Mac also lists
# casks and App Store apps, which Linux cannot install, so Linux keeps the taps and formulae.
restore() {
    local brewfile="$SRC/$LISTS/Brewfile"
    [[ -f "$brewfile" ]] || return 0
    step "Installing what the Brewfile lists"
    if [[ "$OS" != darwin ]]; then
        local filtered
        filtered="$(mktemp)"
        grep -E '^(tap|brew) ' "$brewfile" > "$filtered" || true
        brewfile="$filtered"
    fi
    brew bundle install --no-upgrade --file="$brewfile"
}
