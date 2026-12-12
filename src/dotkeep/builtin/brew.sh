# summary: Brewfile from Homebrew
# requires: brew

capture() {
    step "Refreshing Brewfile"
    HOMEBREW_NO_AUTO_UPDATE=1 brew bundle dump --force --file="$SRC/$LISTS/Brewfile" >/dev/null 2>&1
    entries "$LISTS/Brewfile"
}

restore() {
    [[ -f "$SRC/$LISTS/Brewfile" ]] || return 0
    step "Installing what the Brewfile lists"
    brew bundle install --file="$SRC/$LISTS/Brewfile"
}
